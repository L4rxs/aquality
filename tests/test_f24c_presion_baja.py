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
