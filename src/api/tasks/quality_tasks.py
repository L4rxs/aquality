# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 6B: Tarea Celery para Simulación de Calidad del Agua.
Usa WNTR Quality para calcular Cloro Residual y Edad del Agua.
"""

import logging
import os
import tempfile
from datetime import UTC, datetime

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea
from core.config import settings

logger = logging.getLogger(__name__)

# Configuración de redes activas
REDES = settings.redes.split(",")


def obtener_ruta_inp(red_codigo: str) -> str | None:
    """Ruta local del modelo activo de la red (F11: ``ModelStore``) o None si no tiene."""
    from api.tasks.modelo_activo import ruta_activa

    ruta = ruta_activa(red_codigo)
    return str(ruta) if ruta.is_file() else None


HORAS_MINIMAS_CALIDAD = 72
"""Duración mínima de la simulación de calidad (h).

La edad del agua y el cloro parten de 0 en todos los nudos y necesitan varios
días simulados para estabilizarse. Antes se usaba la duración del modelo, que en
muchas redes es 0 (régimen permanente): la única fila era el instante inicial y
todos los nudos salían con cloro 0 y edad 0 (F24b).
"""


def _fila_de_la_hora(indice_s: list[float], hora_del_dia: int) -> int:
    """Índice de la fila del último día simulado más cercana a ``hora_del_dia``."""
    fin = indice_s[-1]
    objetivo = max(0.0, fin - 24 * 3600 + hora_del_dia * 3600)
    return min(range(len(indice_s)), key=lambda i: abs(indice_s[i] - objetivo))


def _simular_red(db, mun_codigo: str, inp: str, ts: datetime) -> int | None:
    """Cloro residual y edad del agua de una red en la hora actual del último día simulado."""
    import wntr

    cfg = db.execute(
        text("""
        SELECT chlorine_inlet_dose AS cloro_dosis_entrada, chlorine_min_allowed AS cloro_min_admisible,
               decay_constant AS constante_decaimiento,
               chlorine_max_allowed AS cloro_max_admisible, max_water_age_hours AS edad_agua_max_horas
        FROM quality_settings
        WHERE network_id = (SELECT id FROM networks WHERE code = :c)
    """),
        {"c": mun_codigo},
    ).fetchone()
    if not cfg:
        logger.warning("[CALIDAD] %s: sin configuración de calidad", mun_codigo)
        return None
    dosis, cloro_min, decaimiento = float(cfg[0]), float(cfg[1]), float(cfg[2])
    cloro_max = float(cfg[3]) if cfg[3] is not None else 2.0
    edad_max = float(cfg[4]) if cfg[4] is not None else 72.0

    def _modelo(parametro: str):
        wn = wntr.network.WaterNetworkModel(inp)
        wn.options.time.duration = max(int(wn.options.time.duration or 0), HORAS_MINIMAS_CALIDAD * 3600)
        wn.options.time.report_timestep = 3600
        wn.options.quality.parameter = parametro
        return wn

    wn = _modelo("CHEMICAL")
    # Dosis en las fuentes: embalses; solo si no hay, tanques (una fuente CONCEN en un
    # tanque que además recibe agua dosificada duplica la concentración).
    fuentes = list(wn.reservoir_name_list) or list(wn.tank_name_list)
    for r_name in fuentes:
        wn.add_source(name=f"src_{r_name}", node_name=r_name, source_type="CONCEN", quality=dosis, pattern=None)
    for p_name in wn.pipe_name_list:
        wn.get_link(p_name).bulk_coeff = -abs(decaimiento) / 86400.0  # 1/día → 1/s
    with tempfile.TemporaryDirectory(prefix="aq_cal_cloro_") as tmp:
        cloro_df = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(tmp, "cloro")).node["quality"]

    with tempfile.TemporaryDirectory(prefix="aq_cal_edad_") as tmp:
        edad_df = (
            wntr.sim.EpanetSimulator(_modelo("AGE")).run_sim(file_prefix=os.path.join(tmp, "edad")).node["quality"]
            / 3600.0
        )

    hora_local = (ts.hour - 5) % 24  # America/Bogota, sin horario de verano
    fila = _fila_de_la_hora([float(x) for x in cloro_df.index], hora_local)

    mun_id = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": mun_codigo}).scalar()
    if mun_id is None:
        return None

    registros = []
    for nodo_id in cloro_df.columns:
        cloro = float(cloro_df.iloc[fila][nodo_id])
        edad = float(edad_df.iloc[min(fila, len(edad_df) - 1)][nodo_id])
        alerta = "cloro_bajo" if cloro < cloro_min else "cloro_alto" if cloro > cloro_max else None
        if alerta is None and edad > edad_max:
            alerta = "edad_excesiva"
        registros.append(
            {
                "m": mun_id,
                "n": nodo_id,
                "t": ts,
                "c": round(cloro, 4),
                "e": round(edad, 2),
                "cum": cloro_min <= cloro <= cloro_max,
                "a": alerta,
            }
        )

    insert_query = text("""
        INSERT INTO quality_results
        (network_id, node_id, timestamp, residual_chlorine, water_age_hours, is_compliant, alert_type)
        VALUES (:m, :n, :t, :c, :e, :cum, :a)
    """)
    for i in range(0, len(registros), 5000):
        db.execute(insert_query, registros[i : i + 5000])
    return len(registros)


@shared_task(name="api.tasks.quality_tasks.simular_calidad_agua")
def simular_calidad_agua():
    """Simula cloro residual y edad del agua de las redes configuradas y guarda la hora actual."""
    ts = datetime.now(UTC)
    resultados = []

    with sesion_de_tarea() as db:
        for mun_codigo in (c.strip() for c in REDES):
            inp = obtener_ruta_inp(mun_codigo)
            if not inp or not os.path.exists(inp):
                logger.warning("[CALIDAD] %s: no se encontró el modelo activo", mun_codigo)
                continue
            try:
                n = _simular_red(db, mun_codigo, inp, ts)
            except Exception as exc:  # una red con un modelo inválido no frena a las demás
                logger.error("[CALIDAD] %s: la simulación de calidad falló", mun_codigo, exc_info=True)
                resultados.append(f"{mun_codigo}: ERROR {exc}")
                continue
            if n is not None:
                logger.info("[CALIDAD] %s: %d nudos guardados", mun_codigo, n)
                resultados.append(f"{mun_codigo}: OK ({n} nodos)")

        db.commit()
    return {"estado": "exitoso", "detalle": resultados}
