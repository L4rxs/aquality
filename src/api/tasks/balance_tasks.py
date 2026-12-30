# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Phase 6A: Celery task for the water balance (NRW).
Input = reservoirs/tanks (net supply into the network: -demand).
Consumed = junctions (demand).
NRW% = ((input - consumed) / input) * 100.

Queue: default (it does not use WNTR).
"""

import logging

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from api.services.analytics.rules import balance_thresholds

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.balance_tasks.compute_water_balance")
def compute_water_balance():
    """
    Computes the water balance (NRW) for EVERY active network.

    Pipeline:
        1. Query every network that has simulations.
        2. For each network, get the last simulated timestamp.
        3. Composite JOIN with the nodes to separate input (reservoir/tank) from consumed
           (junction).
        4. Compute NRW% and store it in water_balance.

    Returns:
        dict with status and detail per network.
    """
    results = []

    with task_session() as db:
        thresholds = balance_thresholds(db)
        # Get EVERY network with simulations (without depending on the configuration)
        networks = db.execute(
            text("""
            SELECT DISTINCT m.id, m.code, m.name
            FROM networks m
            JOIN simulation_results rs ON rs.network_id = m.id
        """)
        ).fetchall()

        if not networks:
            logger.warning("[BALANCE] No hay redes con datos de simulación")
            return {"estado": "sin_datos", "detalle": []}

        for network_row in networks:
            network_id = network_row[0]
            network_code = network_row[1]
            network_name = network_row[2]

            # Get the last simulation timestamp
            last_ts_row = db.execute(
                text("SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :m"), {"m": network_id}
            ).fetchone()

            if not last_ts_row or not last_ts_row[0]:
                logger.info("[BALANCE] %s: sin datos de simulación", network_code)
                continue

            last_ts = last_ts_row[0]

            # JOIN COMPUESTO OBLIGATORIO (red_id + nodo_id)
            bal = db.execute(
                text("""
                SELECT
                    SUM(CASE WHEN n.type IN ('reservoir', 'tank')
                        THEN -rs.demand ELSE 0 END) AS inflow,
                    SUM(CASE WHEN n.type = 'junction'
                        THEN rs.demand ELSE 0 END) AS consumed
                FROM simulation_results rs
                JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
                WHERE rs.network_id = :m AND rs.timestamp = :t
            """),
                {"m": network_id, "t": last_ts},
            ).fetchone()

            if not bal or bal[0] is None or float(bal[0]) <= 0:
                logger.info("[BALANCE] %s: sin datos para ts=%s", network_code, last_ts)
                continue

            input_value = float(bal[0])
            used_up = float(bal[1]) if bal[1] else 0.0
            # Clamp tiny floating-point residuals (e.g. -1e-13) so loss/NRW are never -0.0 or negative.
            lost = max(0.0, input_value - used_up)
            nrw = round((lost / input_value) * 100, 2) if input_value > 0 else 0.0
            alert = thresholds.critical_nrw_pct is not None and nrw > thresholds.critical_nrw_pct
            # Honest breakdown of the model: without modelled leaks everything consumed is authorized (real/apparent =
            # 0, no made-up split).
            authorized_consumption = round((used_up / input_value) * 100, 2) if input_value > 0 else 0.0

            # Lowest total hourly simulated demand across junctions in the previous 24 h (not measured night flow).
            min_demand_row = db.execute(
                text("""
                SELECT MIN(total) FROM (
                    SELECT SUM(rs.demand) AS total
                    FROM simulation_results rs
                    JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
                    WHERE rs.network_id = :m AND n.type = 'junction'
                      AND rs.timestamp > :t - INTERVAL '24 hours'
                      AND rs.timestamp <= :t
                    GROUP BY rs.timestamp
                ) q
            """),
                {"m": network_id, "t": last_ts},
            ).fetchone()
            min_simulated_demand = float(min_demand_row[0]) if min_demand_row and min_demand_row[0] is not None else 0.0

            db.execute(
                text("""
                INSERT INTO water_balance
                    (network_id, timestamp, inflow_ls,
                     billed_flow_ls, lost_flow_ls,
                     nrw_pct, regulatory_alert,
                     real_losses_pct, apparent_losses_pct,
                     authorized_consumption_pct, min_night_flow_l_conn_day)
                VALUES (:m, :t, :e, :c, :p, :i, :a,
                        0.0, 0.0, :aut, :cmn)
            """),
                {
                    "m": network_id,
                    "t": last_ts,
                    "e": input_value,
                    "c": used_up,
                    "p": lost,
                    "i": nrw,
                    "a": alert,
                    "aut": authorized_consumption,
                    "cmn": min_simulated_demand,
                },
            )

            results.append(
                {
                    "red": network_name,
                    "codigo": network_code,
                    "ianc_pct": nrw,
                    "entrada_ls": input_value,
                    "consumido_ls": used_up,
                    "alerta_tecnica": alert,
                }
            )
            logger.info(
                "[BALANCE] %s: IANC simulado=%.2f%% (entrada=%.4f, consumido=%.4f)%s",
                network_code,
                nrw,
                input_value,
                used_up,
                " [sobre umbral técnico]" if alert else "",
            )

        db.commit()

    logger.info("[BALANCE] ✅ Completado: %d redes procesados", len(results))
    return {"estado": "exitoso", "redes_procesados": len(results), "detalle": results}
