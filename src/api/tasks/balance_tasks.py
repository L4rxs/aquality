# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 6A: Tarea Celery para Balance Hídrico (IANC).
Entrada = Reservorios/Tanks (ABS(demanda)).
Consumido = Junctions (demanda).
IANC% = ((Entrada - Consumido) / Entrada) * 100.

Cola: general (no usa WNTR).
"""

import logging

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.balance_tasks.calcular_balance_hidrico")
def calcular_balance_hidrico():
    """
    Calcula el balance hídrico (IANC) para TODOS las redes activas.

    Pipeline:
        1. Consultar todos las redes que tienen simulaciones.
        2. Para cada red, obtener el último timestamp simulado.
        3. JOIN compuesto con nodos para separar entrada (reservoir/tank)
           vs consumido (junction).
        4. Calcular IANC% y persistir en water_balance.

    Returns:
        dict con estado y detalle por red.
    """
    resultados = []

    with sesion_de_tarea() as db:
        # Obtener TODOS las redes con simulaciones (sin depender de config)
        redes = db.execute(
            text("""
            SELECT DISTINCT m.id, m.code AS codigo, m.name AS nombre
            FROM networks m
            JOIN simulation_results rs ON rs.network_id = m.id
        """)
        ).fetchall()

        if not redes:
            logger.warning("[BALANCE] No hay redes con datos de simulación")
            return {"estado": "sin_datos", "detalle": []}

        for mun_row in redes:
            mun_id = mun_row[0]
            mun_codigo = mun_row[1]
            mun_nombre = mun_row[2]

            # Obtener último timestamp de simulación
            last_ts_row = db.execute(
                text("SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :m"), {"m": mun_id}
            ).fetchone()

            if not last_ts_row or not last_ts_row[0]:
                logger.info("[BALANCE] %s: sin datos de simulación", mun_codigo)
                continue

            last_ts = last_ts_row[0]

            # JOIN COMPUESTO OBLIGATORIO (red_id + nodo_id)
            bal = db.execute(
                text("""
                SELECT
                    SUM(CASE WHEN n.type IN ('reservoir', 'tank')
                        THEN ABS(rs.demand) ELSE 0 END) AS entrada,
                    SUM(CASE WHEN n.type = 'junction'
                        THEN rs.demand ELSE 0 END) AS consumido
                FROM simulation_results rs
                JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
                WHERE rs.network_id = :m AND rs.timestamp = :t
            """),
                {"m": mun_id, "t": last_ts},
            ).fetchone()

            if not bal or not bal[0]:
                logger.info("[BALANCE] %s: sin datos para ts=%s", mun_codigo, last_ts)
                continue

            entrada = float(bal[0])
            consumido = float(bal[1]) if bal[1] else 0.0
            perdido = entrada - consumido
            ianc = round((perdido / entrada) * 100, 2) if entrada > 0 else 0.0
            alerta = ianc > 30.0
            # Desglose honesto del modelo: sin fugas modeladas todo lo
            # consumido es autorizado (reales/aparentes = 0, no inventar split).
            consumo_aut = round((consumido / entrada) * 100, 2) if entrada > 0 else 0.0

            # CMN real: minimo caudal horario total (junctions) en 24h previas.
            cmn_row = db.execute(
                text("""
                SELECT MIN(suma) FROM (
                    SELECT SUM(rs.demand) AS suma
                    FROM simulation_results rs
                    JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
                    WHERE rs.network_id = :m AND n.type = 'junction'
                      AND rs.timestamp > :t - INTERVAL '24 hours'
                      AND rs.timestamp <= :t
                    GROUP BY rs.timestamp
                ) q
            """),
                {"m": mun_id, "t": last_ts},
            ).fetchone()
            cmn = float(cmn_row[0]) if cmn_row and cmn_row[0] is not None else 0.0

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
                    "m": mun_id,
                    "t": last_ts,
                    "e": entrada,
                    "c": consumido,
                    "p": perdido,
                    "i": ianc,
                    "a": alerta,
                    "aut": consumo_aut,
                    "cmn": cmn,
                },
            )

            resultados.append(
                {
                    "red": mun_nombre,
                    "codigo": mun_codigo,
                    "ianc_pct": ianc,
                    "entrada_ls": entrada,
                    "consumido_ls": consumido,
                    "alerta_sspd": alerta,
                }
            )
            logger.info(
                "[BALANCE] %s: IANC=%.2f%% (entrada=%.4f, consumido=%.4f)%s",
                mun_codigo,
                ianc,
                entrada,
                consumido,
                " ⚠️ ALERTA REGULATORIA" if alerta else "",
            )

        db.commit()

    logger.info("[BALANCE] ✅ Completado: %d redes procesados", len(resultados))
    return {"estado": "exitoso", "redes_procesados": len(resultados), "detalle": resultados}
