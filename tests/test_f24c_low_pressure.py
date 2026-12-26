"""F24c, D-M2-9: "Presión baja" of the simulation is an ■ alarm on every screen."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text

from epanet.simulator import PRESSURE_SEVERITY, _grouped_alert

THRESHOLD = {"valor": 15.0, "regla": "P_MIN_DIN_MAS_12500", "nota": None, "estado": "confirmado"}


def test_below_the_minimum_is_alarm_and_above_the_maximum_warning():
    now = datetime.now(UTC)
    outside = [("N1", 9.0), ("N2", 12.0)]
    low = _grouped_alert("presion_baja", THRESHOLD, outside, 10, now, now)
    registration = _grouped_alert("presion_alta", {**THRESHOLD, "valor": 50.0}, [("N3", 60.0)], 10, now, now)
    assert low["severidad"] == "critical" and registration["severidad"] == "warning"
    assert PRESSURE_SEVERITY == {"presion_baja": "critical", "presion_alta": "warning"}
    # The count shown by /overview (detalle.affected_nodes) and the map is the same datum
    assert low["detalle"]["nodos_afectados"] == 2


def test_the_migration_fixes_the_current_alerts():
    import contextlib

    from alembic import command
    from api.core.connection import build_engine
    from scripts import migrations as mig
    from tests.test_f09_alembic import temporary_database

    factory = temporary_database.__wrapped__()
    try:
        url = next(factory)()
        config = mig.configuration(url)
        command.upgrade(config, "0019_impacto_incremental_empalme")
        engine = build_engine(url)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO redes (id, codigo, nombre) VALUES (901, 'f24c', 'Red F24c')"))
            for active in (True, False):
                conn.execute(
                    text("""
                    INSERT INTO alertas (red_id, tipo, severidad, descripcion, origen, activa, detalle)
                    VALUES (901, 'presion_baja', 'warning', 'Prueba F24c', 'simulacion', :a, '{"nodos_afectados": 3}')
                """),
                    {"a": active},
                )

        def severities() -> dict[bool, str]:
            with engine.connect() as conn:
                rows = conn.execute(text("SELECT activa, severidad FROM alertas WHERE red_id = 901")).all()
                return {f.activa: f.severidad for f in rows}

        command.upgrade(config, "0020_presion_baja_alarma")
        assert severities() == {True: "critical", False: "warning"}, "Las históricas quedan como se emitieron"
        command.downgrade(config, "0019_impacto_incremental_empalme")
        assert severities() == {True: "warning", False: "warning"}
        engine.dispose()
    finally:
        with contextlib.suppress(StopIteration):
            next(factory)


def test_remote_control_order_without_simulation_expires_and_is_rejected(db):
    """D-M2-10: a command in "SIMULANDO" without a worker does not stay that way forever."""
    from datetime import timedelta

    from api.tasks.maintenance_tasks import ORDER_SIMULATION_TASK, clean
    from core.celery_app import task_limit

    uid = db.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
    cid, created = db.execute(
        text("""
        INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id, created_at)
        VALUES ('VALVULA_F24C', 'closed', 'pendiente_simulacion', :u, 1, NOW()) RETURNING id, created_at AS creado_en
    """),
        {"u": uid},
    ).one()
    db.commit()
    double = 2 * task_limit(ORDER_SIMULATION_TASK)
    try:
        assert (
            clean(now=created + timedelta(seconds=double - 5), scope={"comandos_scada": [cid]})["comandos_scada"] == 0
        )
        assert (
            clean(now=created + timedelta(seconds=double + 5), scope={"comandos_scada": [cid]})["comandos_scada"] == 1
        )
        status, reason = db.execute(
            text("SELECT status AS estado, rejection_reason AS motivo_rechazo FROM scada_commands WHERE id = :i"),
            {"i": cid},
        ).one()
        assert status == "rechazado" and "No se ejecutó" in reason
    finally:
        db.execute(text("DELETE FROM scada_commands WHERE id = :i"), {"i": cid})
        db.commit()


def test_overview_tells_test_telemetry_apart(client, admin_token, db):
    """D-M2-11: with test readings, /overview does not say "no llegan datos de sensores"."""
    network = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    node = db.execute(text("SELECT id FROM nodes WHERE network_id = :r LIMIT 1"), {"r": network}).scalar()
    before = db.execute(
        text("SELECT COUNT(*) FROM telemetry_averages WHERE network_id = :r AND samples >= 0"), {"r": network}
    ).scalar()
    db.execute(
        text("""
        INSERT INTO telemetry_averages
            (network_id, node_id, window_start, window_end, sensor_type, mean_value, min_value, max_value, samples)
        VALUES (:r, :n, NOW() - INTERVAL '1 hour', NOW(), 'presion', 21.5, 21.0, 22.0, -1)
    """),
        {"r": network, "n": node},
    )
    db.commit()
    try:
        r = client.get(
            f"/api/v1/overview/dashboard?red_id={network}", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 200, r.text
        ai = r.json()["ia"]
        assert ai["telemetria_sensores"] >= 1 and ai["telemetria_con_prueba"] is True
        assert ai["telemetria_solo_prueba"] is (before == 0)
        assert ai["horas_requeridas_deteccion"] == 72 and ai["horas_presion"] >= 1
    finally:
        db.execute(
            text(
                "DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n AND samples = -1"
                " AND mean_value = 21.5 AND window_start > NOW() - INTERVAL '3 hours'"
            ),
            {"r": network, "n": node},
        )
        db.commit()
