# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Phase 6B: Celery task for the water quality simulation.
Uses WNTR Quality to compute residual chlorine and water age.
"""

import logging
import os
import tempfile
from datetime import UTC, datetime

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from core.config import settings

logger = logging.getLogger(__name__)

# Configuration of active networks
NETWORKS = settings.redes.split(",")


def get_inp_path(network_code: str) -> str | None:
    """Local path of the network's active model (F11: ``ModelStore``) or None if it has none."""
    from api.tasks.active_model import active_path

    path = active_path(network_code)
    return str(path) if path.is_file() else None


MIN_QUALITY_HOURS = 72
"""Minimum duration of the quality simulation (h).

Water age and chlorine start from 0 at every node and need several simulated days to settle. The
model's duration used to be used, which is 0 in many networks (steady state): the only row was the
initial instant and every node came out with chlorine 0 and age 0 (F24b).
"""


def _row_for_hour(index_s: list[float], hour_of_day: int) -> int:
    """Index of the row of the last simulated day closest to ``hour_of_day``."""
    end = index_s[-1]
    target = max(0.0, end - 24 * 3600 + hour_of_day * 3600)
    return min(range(len(index_s)), key=lambda i: abs(index_s[i] - target))


def _simulate_network(db, network_code: str, inp: str, ts: datetime) -> int | None:
    """Residual chlorine and water age of a network at the current hour of the last simulated day."""
    import wntr

    cfg = db.execute(
        text("""
        SELECT chlorine_inlet_dose AS cloro_dosis_entrada, chlorine_min_allowed AS cloro_min_admisible,
               decay_constant AS constante_decaimiento,
               chlorine_max_allowed AS cloro_max_admisible, max_water_age_hours AS edad_agua_max_horas
        FROM quality_settings
        WHERE network_id = (SELECT id FROM networks WHERE code = :c)
    """),
        {"c": network_code},
    ).fetchone()
    if not cfg:
        logger.warning("[CALIDAD] %s: sin configuración de calidad", network_code)
        return None
    dose, chlorine_min, decay = float(cfg[0]), float(cfg[1]), float(cfg[2])
    chlorine_max = float(cfg[3]) if cfg[3] is not None else 2.0
    max_age = float(cfg[4]) if cfg[4] is not None else 72.0

    def _model(parameter: str):
        wn = wntr.network.WaterNetworkModel(inp)
        wn.options.time.duration = max(int(wn.options.time.duration or 0), MIN_QUALITY_HOURS * 3600)
        wn.options.time.report_timestep = 3600
        wn.options.quality.parameter = parameter
        return wn

    wn = _model("CHEMICAL")
    # Dose at the sources: reservoirs; only if there are none, tanks (a CONCEN source in a tank that also receives
    # dosed water doubles the concentration).
    sources = list(wn.reservoir_name_list) or list(wn.tank_name_list)
    for r_name in sources:
        wn.add_source(name=f"src_{r_name}", node_name=r_name, source_type="CONCEN", quality=dose, pattern=None)
    for p_name in wn.pipe_name_list:
        wn.get_link(p_name).bulk_coeff = -abs(decay) / 86400.0  # 1/day → 1/s
    with tempfile.TemporaryDirectory(prefix="aq_cal_cloro_") as tmp:
        chlorine_df = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(tmp, "cloro")).node["quality"]

    with tempfile.TemporaryDirectory(prefix="aq_cal_edad_") as tmp:
        age_df = (
            wntr.sim.EpanetSimulator(_model("AGE")).run_sim(file_prefix=os.path.join(tmp, "edad")).node["quality"]
            / 3600.0
        )

    local_hour = (ts.hour - 5) % 24  # America/Bogota, without daylight saving time
    row = _row_for_hour([float(x) for x in chlorine_df.index], local_hour)

    network_id = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": network_code}).scalar()
    if network_id is None:
        return None

    records = []
    for node_id in chlorine_df.columns:
        chlorine = float(chlorine_df.iloc[row][node_id])
        age = float(age_df.iloc[min(row, len(age_df) - 1)][node_id])
        alert = "cloro_bajo" if chlorine < chlorine_min else "cloro_alto" if chlorine > chlorine_max else None
        if alert is None and age > max_age:
            alert = "edad_excesiva"
        records.append(
            {
                "m": network_id,
                "n": node_id,
                "t": ts,
                "c": round(chlorine, 4),
                "e": round(age, 2),
                "cum": chlorine_min <= chlorine <= chlorine_max,
                "a": alert,
            }
        )

    insert_query = text("""
        INSERT INTO quality_results
        (network_id, node_id, timestamp, residual_chlorine, water_age_hours, is_compliant, alert_type)
        VALUES (:m, :n, :t, :c, :e, :cum, :a)
    """)
    for i in range(0, len(records), 5000):
        db.execute(insert_query, records[i : i + 5000])
    return len(records)


@shared_task(name="api.tasks.quality_tasks.simulate_water_quality")
def simulate_water_quality():
    """Simulates residual chlorine and water age of the configured networks and stores the current hour."""
    ts = datetime.now(UTC)
    results = []

    with task_session() as db:
        for network_code in (c.strip() for c in NETWORKS):
            inp = get_inp_path(network_code)
            if not inp or not os.path.exists(inp):
                logger.warning("[CALIDAD] %s: no se encontró el modelo activo", network_code)
                continue
            try:
                n = _simulate_network(db, network_code, inp, ts)
            except Exception as exc:  # a network with an invalid model does not stop the others
                logger.error("[CALIDAD] %s: la simulación de calidad falló", network_code, exc_info=True)
                results.append(f"{network_code}: ERROR {exc}")
                continue
            if n is not None:
                logger.info("[CALIDAD] %s: %d nudos guardados", network_code, n)
                results.append(f"{network_code}: OK ({n} nodos)")

        db.commit()
    return {"estado": "exitoso", "detalle": results}
