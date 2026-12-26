"""F24c, D-M2-9: "Presión baja" de la simulación es ■ alarma en todas las pantallas."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import text

from epanet.simulator import SEVERIDAD_PRESION, _alerta_agrupada

UMBRAL = {"valor": 15.0, "regla": "P_MIN_DIN_MAS_12500", "nota": None, "estado": "confirmado"}


def test_bajo_la_minima_es_alarma_y_sobre_la_maxima_advertencia():
    ahora = datetime.now(UTC)
    fuera = [("N1", 9.0), ("N2", 12.0)]
    baja = _alerta_agrupada("presion_baja", UMBRAL, fuera, 10, ahora, ahora)
    alta = _alerta_agrupada("presion_alta", {**UMBRAL, "valor": 50.0}, [("N3", 60.0)], 10, ahora, ahora)
    assert baja["severidad"] == "critical" and alta["severidad"] == "warning"
    assert SEVERIDAD_PRESION == {"presion_baja": "critical", "presion_alta": "warning"}
    # El conteo que muestran /overview (detalle.nodos_afectados) y el mapa es el mismo dato
    assert baja["detalle"]["nodos_afectados"] == 2


def test_la_migracion_corrige_las_alertas_vigentes():
    import contextlib

    from alembic import command
    from api.core.conexion import crear_engine
    from scripts import migraciones as mig
    from tests.test_f09_alembic import base_temporal

    fabrica = base_temporal.__wrapped__()
    try:
        url = next(fabrica)()
        config = mig.configuracion(url)
        command.upgrade(config, "0019_impacto_incremental_empalme")
        engine = crear_engine(url)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO redes (id, codigo, nombre) VALUES (901, 'f24c', 'Red F24c')"))
            for activa in (True, False):
                conn.execute(
                    text("""
                    INSERT INTO alertas (red_id, tipo, severidad, descripcion, origen, activa, detalle)
                    VALUES (901, 'presion_baja', 'warning', 'Prueba F24c', 'simulacion', :a, '{"nodos_afectados": 3}')
                """),
                    {"a": activa},
                )

        def severidades() -> dict[bool, str]:
            with engine.connect() as conn:
                filas = conn.execute(text("SELECT activa, severidad FROM alertas WHERE red_id = 901")).all()
                return {f.activa: f.severidad for f in filas}

        command.upgrade(config, "0020_presion_baja_alarma")
        assert severidades() == {True: "critical", False: "warning"}, "Las históricas quedan como se emitieron"
        command.downgrade(config, "0019_impacto_incremental_empalme")
        assert severidades() == {True: "warning", False: "warning"}
        engine.dispose()
    finally:
        with contextlib.suppress(StopIteration):
            next(fabrica)


def test_orden_de_telecontrol_sin_simulacion_vence_y_se_rechaza(db):
    """D-M2-10: una orden en "SIMULANDO" sin worker no queda así para siempre."""
    from datetime import timedelta

    from api.tasks.mantenimiento_tasks import TAREA_SIMULAR_ORDEN, limpiar
    from core.celery_app import limite_tarea

    uid = db.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
    cid, creado = db.execute(
        text("""
        INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id, created_at)
        VALUES ('VALVULA_F24C', 'closed', 'pendiente_simulacion', :u, 1, NOW()) RETURNING id, created_at AS creado_en
    """),
        {"u": uid},
    ).one()
    db.commit()
    doble = 2 * limite_tarea(TAREA_SIMULAR_ORDEN)
    try:
        assert (
            limpiar(ahora=creado + timedelta(seconds=doble - 5), ambito={"comandos_scada": [cid]})["comandos_scada"]
            == 0
        )
        assert (
            limpiar(ahora=creado + timedelta(seconds=doble + 5), ambito={"comandos_scada": [cid]})["comandos_scada"]
            == 1
        )
        estado, motivo = db.execute(
            text("SELECT status AS estado, rejection_reason AS motivo_rechazo FROM scada_commands WHERE id = :i"),
            {"i": cid},
        ).one()
        assert estado == "rechazado" and "No se ejecutó" in motivo
    finally:
        db.execute(text("DELETE FROM scada_commands WHERE id = :i"), {"i": cid})
        db.commit()


def test_overview_distingue_telemetria_de_prueba(client, admin_token, db):
    """D-M2-11: con lecturas de prueba, /overview no dice "no llegan datos de sensores"."""
    red = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    nodo = db.execute(text("SELECT id FROM nodes WHERE network_id = :r LIMIT 1"), {"r": red}).scalar()
    antes = db.execute(
        text("SELECT COUNT(*) FROM telemetry_averages WHERE network_id = :r AND samples >= 0"), {"r": red}
    ).scalar()
    db.execute(
        text("""
        INSERT INTO telemetry_averages
            (network_id, node_id, window_start, window_end, sensor_type, mean_value, min_value, max_value, samples)
        VALUES (:r, :n, NOW() - INTERVAL '1 hour', NOW(), 'presion', 21.5, 21.0, 22.0, -1)
    """),
        {"r": red, "n": nodo},
    )
    db.commit()
    try:
        r = client.get(f"/api/v1/overview/dashboard?red_id={red}", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200, r.text
        ia = r.json()["ia"]
        assert ia["telemetria_sensores"] >= 1 and ia["telemetria_con_prueba"] is True
        assert ia["telemetria_solo_prueba"] is (antes == 0)
        assert ia["horas_requeridas_deteccion"] == 72 and ia["horas_presion"] >= 1
    finally:
        db.execute(
            text(
                "DELETE FROM telemetry_averages WHERE network_id = :r AND node_id = :n AND samples = -1"
                " AND mean_value = 21.5 AND window_start > NOW() - INTERVAL '3 hours'"
            ),
            {"r": red, "n": nodo},
        )
        db.commit()
