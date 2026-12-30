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
def network_id(db) -> int:
    """A network with nothing pending."""
    network = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar_one()
    for table in ("alerts", "scada_commands", "visit_plans", "calibrations", "telemetry_averages"):
        db.execute(text(f"DELETE FROM {table} WHERE network_id = :r"), {"r": network})
    return network


def _by_module(db, network_id, role="admin"):
    return {i.module: i for i in svc.module_attention(db, role, network_id).items}


def _alert(db, network_id, origin, severity, *, active=True, attended=False):
    if origin == "analitica":
        db.execute(
            text("""
            INSERT INTO alerts (network_id, node_id, type, severity, description, origin, detail, is_active,
                                acknowledged_at)
            VALUES (:r, (SELECT id FROM nodes WHERE network_id = :r ORDER BY id LIMIT 1), 'caudal_nocturno_alto',
                    :s, 'prueba', :o, CAST('{"tipo_sensor": "caudal", "metodo": "cusum_mnf"}' AS jsonb), :a,
                    CASE WHEN :t THEN NOW() END)
        """),
            {"r": network_id, "s": severity, "o": origin, "a": active, "t": attended},
        )
        return
    db.execute(
        text("""
        INSERT INTO alerts (network_id, type, severity, description, origin, is_active, acknowledged_at)
        VALUES (:r, 'presion_baja', :s, 'prueba', :o, :a, CASE WHEN :t THEN NOW() END)
    """),
        {"r": network_id, "s": severity, "o": origin, "a": active, "t": attended},
    )


def _order(db, network_id, status, high_risk):
    db.execute(
        text("""
        INSERT INTO scada_commands (valve_id, requested_status, status, is_high_risk, network_id, user_id)
        VALUES ('V1', 'closed', :s, :h, :r, (SELECT MIN(id) FROM users))
    """),
        {"s": status, "h": high_risk, "r": network_id},
    )


def _visit(db, network_id, days, hour="08:00"):
    db.execute(
        text("""
        INSERT INTO visit_plans (network_id, name, visit_date, status)
        VALUES (:r, 'prueba',
                ((NOW() AT TIME ZONE 'America/Bogota')::date + CAST(:d AS integer) + CAST(:h AS time))
                AT TIME ZONE 'America/Bogota', 'abierto')
    """),
        {"r": network_id, "d": days, "h": hour},
    )


def _sensor(status):
    return {
        "status": status,
        "name": "Presión",
        "node_id": "N1",
        "unit": "mca",
        "value": 8.25,
        "band": {"min": 15.0, "max": 50.0},
        "last_reading": "2026-12-22T10:00:00+00:00",
    }


def test_nothing_pending_only_reports_missing_data(db, network_id):
    items = _by_module(db, network_id)
    assert items["telemetry"].level == "no_data" and items["telemetry"].count is None
    assert {i.level for m, i in items.items() if m != "signatures"} == {"no_data"}


def test_only_open_alerts_count_and_each_origin_goes_to_its_module(db, network_id):
    _alert(db, network_id, "simulacion", "warning")
    _alert(db, network_id, "simulacion", "critical")
    _alert(db, network_id, "simulacion", "critical", active=False)
    _alert(db, network_id, "simulacion", "critical", attended=True)
    _alert(db, network_id, "simulacion", "info")
    _alert(db, network_id, "ia_telemetria", "warning")
    _alert(db, network_id, "analitica", "warning")
    items = _by_module(db, network_id)
    assert (items["map"].level, items["map"].count) == ("alarm", 2)
    assert items["map"].message == "2 alertas sin atender"
    assert (items["stumpy"].level, items["stumpy"].message) == ("warning", "2 alertas sin atender")


@pytest.mark.parametrize(("high_risk", "level"), [(False, "notice"), (True, "warning")])
def test_orders_waiting_for_a_decision(db, network_id, high_risk, level):
    _order(db, network_id, "simulacion_exitosa", high_risk)
    _order(db, network_id, "orden_registrada", True)
    item = _by_module(db, network_id)["remote-control"]
    assert (item.level, item.count, item.message) == (level, 1, "1 orden por decidir")


def test_overdue_visits_win_over_todays_and_future_ones_are_silent(db, network_id):
    _visit(db, network_id, 1)
    assert "visits" not in _by_module(db, network_id)
    _visit(db, network_id, 0)
    assert (_by_module(db, network_id)["visits"].level, _by_module(db, network_id)["visits"].message) == (
        "notice",
        "1 visita para hoy",
    )
    _visit(db, network_id, 0, "23:30")  # already tomorrow in UTC
    assert _by_module(db, network_id)["visits"].message == "2 visitas para hoy"
    _visit(db, network_id, -1, "23:30")
    assert _by_module(db, network_id)["visits"].message == "1 visita vencida sin cerrar"


@pytest.mark.parametrize(
    ("states", "level", "message"),
    [
        (["normal"], None, None),
        (["normal", "bajo", "alto"], "alarm", "2 sensores fuera de banda"),
        (["alto", "sin_conexion"], "warning", "1 sensor fuera de banda"),
        (["sin_conexion"], "warning", "1 sensor sin conexión"),
    ],
)
def test_telemetry_uses_the_status_of_its_own_screen(db, network_id, monkeypatch, states, level, message):
    sensors = {"sensors": [_sensor(s) for s in states]}
    monkeypatch.setattr(svc.telemetry_summary, "summary", lambda _db, _network: sensors)
    item = _by_module(db, network_id).get("telemetry")
    assert (item and item.level, item and item.message) == (level, message)


def test_details_say_what_where_and_put_the_worst_first(db, network_id, monkeypatch):
    _alert(db, network_id, "simulacion", "critical")
    db.execute(
        text("UPDATE alerts SET current_value = 3.32, threshold_used = 15 WHERE network_id = :r"), {"r": network_id}
    )
    for _ in range(svc.MAX_DETAILS + 1):
        _alert(db, network_id, "simulacion", "warning")
    _order(db, network_id, "simulacion_exitosa", True)
    monkeypatch.setattr(
        svc.telemetry_summary, "summary", lambda _db, _network: {"sensors": [_sensor("sin_conexion"), _sensor("bajo")]}
    )
    items = _by_module(db, network_id)
    alerts = items["map"]
    assert (alerts.level, alerts.count, len(alerts.details)) == ("alarm", svc.MAX_DETAILS + 2, svc.MAX_DETAILS)
    assert (alerts.details[0].title, alerts.details[0].note) == (
        "Presión baja",
        "Baja hasta 3,3 mca; el límite es 15,0 mca.",
    )
    assert alerts.details[1].note == "prueba"  # without both values, the alert's own text
    assert alerts.details[0].network and alerts.details[0].since
    assert items["remote-control"].details[0].title == "Cerrar la válvula V1"
    assert "Riesgo alto" in items["remote-control"].details[0].note
    # One kind at a time: the count, the message and the details always speak of the same thing
    assert [d.note for d in items["telemetry"].details] == ["8,2 mca. Por debajo de 15,0 mca"]


def test_most_severe_first(db, network_id):
    _visit(db, network_id, 0)
    _order(db, network_id, "simulacion_exitosa", True)
    _alert(db, network_id, "simulacion", "critical")
    levels = [i.level for i in svc.module_attention(db, "admin", network_id).items]
    assert levels == sorted(levels, key=svc.SEVERITY_ORDER.__getitem__) and levels[0] == "alarm"


def test_a_failing_check_is_reported_and_does_not_hide_the_others(db, network_id, monkeypatch):
    def broken(session, _network):
        session.execute(text("SELECT * FROM tabla_que_no_existe"))

    def slow(session, _network):
        session.execute(text("SELECT pg_sleep(5)"))

    monkeypatch.setattr(svc, "CHECK_TIMEOUT_MS", 200)
    monkeypatch.setattr(
        svc,
        "CHECKS",
        (
            svc.Check("map", svc.EVERYONE, broken),
            svc.Check("stumpy", svc.EVERYONE, slow),
            svc.Check("visits", svc.FIELD_WORK, svc._visits),
        ),
    )
    _visit(db, network_id, 0)
    result = svc.module_attention(db, "admin", network_id)
    assert result.unavailable == ["map", "stumpy"]
    assert [i.module for i in result.items] == ["visits"]


@pytest.mark.parametrize(
    ("role", "hidden"),
    [
        ("admin", set()),
        ("ingeniero", set()),
        ("operador", {"remote-control", "calibrations", "quality", "signatures"}),
        ("gerencia", {"remote-control", "calibrations", "visits", "signatures"}),
    ],
)
def test_each_role_only_runs_the_checks_of_its_modules(db, network_id, monkeypatch, role, hidden):
    ran = []
    monkeypatch.setattr(
        svc, "CHECKS", tuple(c._replace(run=lambda _db, _network, m=c.module: ran.append(m)) for c in svc.CHECKS)
    )
    svc.module_attention(db, role, network_id)
    assert set(ran) == ALL_MODULES - hidden


def test_endpoint_needs_a_session_and_matches_its_contract(client, admin_token):
    assert client.get(URL).status_code == 401
    r = client.get(URL, headers={"Authorization": f"Bearer {admin_token}"})
    assert r.status_code == 200, r.text
    assert r.json()["network_id"] is None and r.json()["unavailable"] == []
    assert {i["module"] for i in r.json()["items"]} <= ALL_MODULES
