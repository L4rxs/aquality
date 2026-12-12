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


def test_la_migracion_corrige_las_alertas_vigentes(db):
    import importlib.util
    from pathlib import Path
    from types import SimpleNamespace

    ruta = Path(__file__).resolve().parent.parent / "alembic" / "versions" / "0020_presion_baja_alarma.py"
    spec = importlib.util.spec_from_file_location("migracion_0020", ruta)
    assert spec and spec.loader
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    mig.op = SimpleNamespace(get_bind=lambda: db)
    ids = []
    try:
        for activa in (True, False):
            ids.append(
                db.execute(
                    text("""
                INSERT INTO alertas (red_id, tipo, severidad, descripcion, origen, activa, detalle)
                VALUES (1, 'presion_baja', 'warning', 'Prueba F24c', 'simulacion', :a, '{"nodos_afectados": 3}')
                RETURNING id
            """),
                    {"a": activa},
                ).scalar()
            )
        mig.upgrade()
        sev = dict(db.execute(text("SELECT activa, severidad FROM alertas WHERE id = ANY(:i)"), {"i": ids}).fetchall())
        assert sev == {True: "critical", False: "warning"}, "Las históricas quedan como se emitieron"
        mig.downgrade()
        sev = dict(db.execute(text("SELECT activa, severidad FROM alertas WHERE id = ANY(:i)"), {"i": ids}).fetchall())
        assert sev == {True: "warning", False: "warning"}
    finally:
        db.rollback()


def test_orden_de_telecontrol_sin_simulacion_vence_y_se_rechaza(db):
    """D-M2-10: una orden en "SIMULANDO" sin worker no queda así para siempre."""
    from datetime import timedelta

    from api.tasks.mantenimiento_tasks import TAREA_SIMULAR_ORDEN, limpiar
    from core.celery_app import limite_tarea

    uid = db.execute(text("SELECT id FROM usuarios ORDER BY id LIMIT 1")).scalar()
    cid, creado = db.execute(
        text("""
        INSERT INTO comandos_scada (valvula_id, estado_solicitado, estado, usuario_id, red_id, creado_en)
        VALUES ('VALVULA_F24C', 'closed', 'pendiente_simulacion', :u, 1, NOW()) RETURNING id, creado_en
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
            text("SELECT estado, motivo_rechazo FROM comandos_scada WHERE id = :i"), {"i": cid}
        ).one()
        assert estado == "rechazado" and "No se ejecutó" in motivo
    finally:
        db.execute(text("DELETE FROM comandos_scada WHERE id = :i"), {"i": cid})
        db.commit()


def test_overview_distingue_telemetria_de_prueba(client, admin_token, db):
    """D-M2-11: con lecturas de prueba, /overview no dice "no llegan datos de sensores"."""
    red = db.execute(text("SELECT id FROM redes WHERE codigo = 'cerete'")).scalar()
    nodo = db.execute(text("SELECT id FROM nodos WHERE red_id = :r LIMIT 1"), {"r": red}).scalar()
    antes = db.execute(
        text("SELECT COUNT(*) FROM telemetria_promedios WHERE red_id = :r AND muestras >= 0"), {"r": red}
    ).scalar()
    db.execute(
        text("""
        INSERT INTO telemetria_promedios
            (red_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor, valor_prom, valor_min, valor_max, muestras)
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
                "DELETE FROM telemetria_promedios WHERE red_id = :r AND nodo_id = :n AND muestras = -1"
                " AND valor_prom = 21.5 AND ventana_inicio > NOW() - INTERVAL '3 hours'"
            ),
            {"r": red, "n": nodo},
        )
        db.commit()
