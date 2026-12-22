# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Shift board of the module launcher: real pending work, by role, isolated and fault tolerant."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services import module_attention as svc

URL = "/api/v1/modules/attention"
ALL_MODULES = {c.module for c in svc.CHECKS}


@pytest.fixture
def db(admin_token):  # it also creates the user the orders need
    """Everything a test writes is rolled back."""
    session = SessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def red_id(db) -> int:
    """A network with nothing pending."""
    red = db.execute(text("SELECT id FROM redes WHERE codigo = 'cerete'")).scalar_one()
    for table in ("alertas", "comandos_scada", "planes_visita", "calibraciones", "telemetria_promedios"):
        db.execute(text(f"DELETE FROM {table} WHERE red_id = :r"), {"r": red})
    return red


def _by_module(db, red_id, role="admin"):
    return {i.module: i for i in svc.module_attention(db, role, red_id).items}


def _alert(db, red_id, origin, severity, *, active=True, attended=False):
    db.execute(
        text("""
        INSERT INTO alertas (red_id, tipo, severidad, descripcion, origen, activa, atendida_en)
        VALUES (:r, 'presion_baja', :s, 'prueba', :o, :a, CASE WHEN :t THEN NOW() END)
    """),
        {"r": red_id, "s": severity, "o": origin, "a": active, "t": attended},
    )


def _order(db, red_id, status, high_risk):
    db.execute(
        text("""
        INSERT INTO comandos_scada (valvula_id, estado_solicitado, estado, riesgo_alto, red_id, usuario_id)
        VALUES ('V1', 'closed', :s, :h, :r, (SELECT MIN(id) FROM usuarios))
    """),
        {"s": status, "h": high_risk, "r": red_id},
    )


def _visit(db, red_id, days):
    db.execute(
        text("""
        INSERT INTO planes_visita (red_id, nombre, fecha_visita, estado)
        VALUES (:r, 'prueba', (NOW() AT TIME ZONE 'America/Bogota')::date + CAST(:d AS integer), 'abierto')
    """),
        {"r": red_id, "d": days},
    )


def test_nothing_pending_only_reports_missing_data(db, red_id):
    items = _by_module(db, red_id)
    assert items["telemetria"].level == "no_data" and items["telemetria"].count is None
    assert {i.level for m, i in items.items() if m != "firma"} == {"no_data"}


def test_only_open_alerts_count_and_each_origin_goes_to_its_module(db, red_id):
    _alert(db, red_id, "simulacion", "warning")
    _alert(db, red_id, "simulacion", "critical")
    _alert(db, red_id, "simulacion", "critical", active=False)
    _alert(db, red_id, "simulacion", "critical", attended=True)
    _alert(db, red_id, "simulacion", "info")
    _alert(db, red_id, "ia_telemetria", "warning")
    items = _by_module(db, red_id)
    assert (items["mapa"].level, items["mapa"].count) == ("alarm", 2)
    assert items["mapa"].message == "2 alertas sin atender"
    assert (items["stumpy"].level, items["stumpy"].message) == ("warning", "1 alerta sin atender")


@pytest.mark.parametrize(("high_risk", "level"), [(False, "notice"), (True, "warning")])
def test_orders_waiting_for_a_decision(db, red_id, high_risk, level):
    _order(db, red_id, "simulacion_exitosa", high_risk)
    _order(db, red_id, "ejecutado", True)
    item = _by_module(db, red_id)["telecontrol"]
    assert (item.level, item.count, item.message) == (level, 1, "1 orden por decidir")


def test_overdue_visits_win_over_todays_and_future_ones_are_silent(db, red_id):
    _visit(db, red_id, 1)
    assert "visitas" not in _by_module(db, red_id)
    _visit(db, red_id, 0)
    assert (_by_module(db, red_id)["visitas"].level, _by_module(db, red_id)["visitas"].message) == (
        "notice",
        "1 visita para hoy",
    )
    _visit(db, red_id, -1)
    assert _by_module(db, red_id)["visitas"].message == "1 visita vencida sin cerrar"


@pytest.mark.parametrize(
    ("states", "level", "message"),
    [
        (["normal"], None, None),
        (["normal", "bajo", "alto"], "alarm", "2 sensores fuera de banda"),
        (["alto", "sin_conexion"], "warning", "1 sensor fuera de banda"),
        (["sin_conexion"], "warning", "1 sensor sin conexión"),
    ],
)
def test_telemetry_uses_the_status_of_its_own_screen(db, red_id, monkeypatch, states, level, message):
    sensors = {"sensores": [{"estado": s} for s in states]}
    monkeypatch.setattr(svc.telemetria_resumen, "resumen", lambda _db, _red: sensors)
    item = _by_module(db, red_id).get("telemetria")
    assert (item and item.level, item and item.message) == (level, message)


def test_most_severe_first(db, red_id):
    _visit(db, red_id, 0)
    _order(db, red_id, "simulacion_exitosa", True)
    _alert(db, red_id, "simulacion", "critical")
    levels = [i.level for i in svc.module_attention(db, "admin", red_id).items]
    assert levels == sorted(levels, key=svc.SEVERITY_ORDER.__getitem__) and levels[0] == "alarm"


def test_a_failing_check_is_reported_and_does_not_hide_the_others(db, red_id, monkeypatch):
    def broken(session, _red):
        session.execute(text("SELECT * FROM tabla_que_no_existe"))

    def slow(session, _red):
        session.execute(text("SELECT pg_sleep(5)"))

    monkeypatch.setattr(svc, "CHECK_TIMEOUT_MS", 200)
    monkeypatch.setattr(
        svc,
        "CHECKS",
        (
            svc.Check("mapa", svc.EVERYONE, broken),
            svc.Check("stumpy", svc.EVERYONE, slow),
            svc.Check("visitas", svc.FIELD_WORK, svc._visits),
        ),
    )
    _visit(db, red_id, 0)
    result = svc.module_attention(db, "admin", red_id)
    assert result.unavailable == ["mapa", "stumpy"]
    assert [i.module for i in result.items] == ["visitas"]


@pytest.mark.parametrize(
    ("role", "hidden"),
    [
        ("admin", set()),
        ("ingeniero", set()),
        ("operador", {"telecontrol", "calibracion", "calidad", "firma"}),
        ("gerencia", {"telecontrol", "calibracion", "visitas", "firma"}),
    ],
)
def test_each_role_only_runs_the_checks_of_its_modules(db, red_id, monkeypatch, role, hidden):
    ran = []
    monkeypatch.setattr(
        svc, "CHECKS", tuple(c._replace(run=lambda _db, _red, m=c.module: ran.append(m)) for c in svc.CHECKS)
    )
    svc.module_attention(db, role, red_id)
    assert set(ran) == ALL_MODULES - hidden


def test_endpoint_needs_a_session_and_matches_its_contract(client, admin_token):
    assert client.get(URL).status_code == 401
    r = client.get(URL, headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200, r.text
    assert r.json()["network_id"] is None and r.json()["unavailable"] == []
    assert {i["module"] for i in r.json()["items"]} <= ALL_MODULES
