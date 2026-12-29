# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Celery tasks of the IoT/SCADA telemetry.

Periodic tasks of the telemetry pipeline:

1. Aggregation: telemetry_raw → telemetry_averages (5 min windows with date_bin)
2. Twin-sensor fusion: compares measured averages with the most recent simulation
3. Deviation alerts: if |delta| exceeds the rule DESVIACION_TELEMETRIA_PCT → INSERT in the alerts
   table with type 'desviacion_telemetria'. It does not depend on ANALYTICS_ENABLED
4. Cleanup: deletes raw data older than 7 days

Queue: default. NEVER use a simulation queue.
SQL pattern: text() + dict. JOINs with nodes always with the composite PK (network_id, id).
Time zone: everything in UTC.
"""

# =============================================================================
# 1. IMPORTS (strict order: stdlib → third-party → local)
# =============================================================================

import logging
from datetime import UTC, datetime

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from api.services.regulatory import TELEMETRY_DEVIATION, RegulatoryService

logger = logging.getLogger(__name__)

NO_DEVIATION_RULE = (
    f"Sin evaluar la desviación entre telemetría y modelo: la regla {TELEMETRY_DEVIATION} no existe, está inactiva "
    "o no tiene valor"
)


# =============================================================================
# 2. TASK: aggregate + fuse + deviation alerts
# =============================================================================


@shared_task(name="api.tasks.telemetry_tasks.aggregate_fuse_telemetry")
def aggregate_fuse_telemetry():
    """
    Periodic pipeline (every 5 min through Celery Beat):

    Step 1 — Aggregation:
        Groups telemetry_raw (last 10 min, 'valido' quality)
        in fixed 5 min windows with date_bin().
        Inserts averages in telemetry_averages.

    Step 2 — Twin-sensor fusion:
        Compares measured averages (telemetry_averages, last hour)
        with the most recent simulation (simulation_results).
        Uses LEFT JOIN LATERAL to avoid N+1 queries.

    Step 3 — Deviation alerts:
        If |measured - simulated| / simulated exceeds DESVIACION_TELEMETRIA_PCT (`audit_rules`)
        → inserts an alert of type 'desviacion_telemetria', severity 'alta'. Without that rule
        no percentage is assumed: no alert is evaluated and the result says why.

    Returns:
        dict: {"agregados": "ok", "alertas_desviacion": N}, plus "motivo" if it was not evaluated
    """
    logger.info("[TELEMETRIA] Iniciando agregación + fusión...")

    with task_session() as db:
        # =============================================================================
        # STEP 1: aggregate raw → averages (fixed 5 min windows, date_bin)
        # =============================================================================
        # date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') creates aligned
        # tumbling windows. date_trunc-interval is forbidden because it overlaps.
        # Only 'valido' data of the last 10 min (safety margin).
        # 7.5-hardening: idempotent UPSERT
        db.execute(
            text("""
            INSERT INTO telemetry_averages
                (network_id, node_id, window_start, window_end,
                 sensor_type, mean_value, min_value, max_value, samples)
            SELECT
                network_id,
                node_id,
                date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') AS v_start,
                date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') + INTERVAL '5 minutes' AS v_end,
                sensor_type,
                AVG(value),
                MIN(value),
                MAX(value),
                COUNT(*)
            FROM telemetry_raw
            WHERE timestamp > NOW() - INTERVAL '10 minutes'
              AND data_quality = 'valido'
            GROUP BY network_id, node_id, v_start, v_end, sensor_type
            ON CONFLICT (network_id, node_id, sensor_type, window_start) DO UPDATE SET
                mean_value = EXCLUDED.mean_value,
                min_value = EXCLUDED.min_value,
                max_value = EXCLUDED.max_value,
                samples = EXCLUDED.samples
        """)
        )
        db.commit()
        logger.info("[TELEMETRIA] Paso 1: Agregación completada.")

        # =============================================================================
        # STEP 2: twin-sensor fusion (pressure: measured against simulated)
        # =============================================================================
        # JOIN by (network, node, hour): each measured average is compared
        # with the simulated pressure of its same hour.
        # Only the 'presion' sensor type (the variable comparable with simulation_results.pressure).
        alerts = 0

        rows = db.execute(
            text("""
            SELECT
                p.network_id,
                p.node_id,
                p.mean_value AS measured,
                r.pressure    AS simulated
            FROM telemetry_averages p
            -- Cruce temporal exacto (R3): la hora simulada que contiene la
            -- ventana medida, no "la última fila simulada" del nodo.
            LEFT JOIN simulation_results r
                ON r.node_id = p.node_id
               AND r.network_id = p.network_id
               AND r.timestamp = date_bin('1 hour', p.window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00')
            WHERE p.window_end > NOW() - INTERVAL '1 hour'
              AND p.sensor_type = 'presion'
        """)
        ).fetchall()

        # =============================================================================
        # STEP 3: alerts for deviation above the rule (15 % since the first version)
        # =============================================================================
        rule = RegulatoryService(db).rule(TELEMETRY_DEVIATION)
        limit_pct = rule["valor_max"] if rule else None
        if limit_pct is None:
            logger.warning("[TELEMETRIA] %s", NO_DEVIATION_RULE)
            rows = []
        alert_params = []
        for row in rows:
            if row.simulated and row.simulated > 0:
                delta_pct = abs(row.measured - row.simulated) / row.simulated * 100
                if delta_pct > limit_pct:
                    alert_params.append(
                        {
                            "m": row.network_id,
                            "n": row.node_id,
                            "desc": (
                                f"Desviación {delta_pct:.1f}% (medido:{row.measured:.2f} simulado:{row.simulated:.2f})"
                            ),
                        }
                    )

        # Batch insert of alerts (avoids a loop of single INSERTs)
        if alert_params:
            db.execute(
                text("""
                    INSERT INTO alerts
                        (network_id, node_id, type, severity,
                         description, suggested_action, origin)
                    VALUES
                        (:m, :n, 'desviacion_telemetria', 'alta',
                         :desc, 'Verificar sensor o fuga física', 'telemetria')
                """),
                alert_params,
            )
            alerts = len(alert_params)

        db.commit()

    logger.info("[TELEMETRIA] ✅ Completado: alertas_desviacion=%d", alerts)
    result = {"agregados": "ok", "alertas_desviacion": alerts}
    if limit_pct is None:
        result["motivo"] = NO_DEVIATION_RULE
    return result


# =============================================================================
# 3. TASK: cleanup of raw data (7-day retention)
# =============================================================================


@shared_task(name="api.tasks.telemetry_tasks.clean_raw_telemetry")
def clean_raw_telemetry():
    """
    Deletes telemetry_raw records older than 7 days.

    Runs daily through Celery Beat.
    The relevant data was already aggregated in telemetry_averages (2-year retention).

    Returns:
        dict: {"eliminados": N, "timestamp": "ISO-8601"}
    """
    logger.info("[TELEMETRIA] Limpieza de datos crudos > 7 días...")

    with task_session() as db:
        result = db.execute(
            text("""
            DELETE FROM telemetry_raw
            WHERE timestamp < NOW() - INTERVAL '7 days'
        """)
        )
        removed = result.rowcount
        db.commit()

    logger.info("[TELEMETRIA] ✅ Limpieza: %d registros eliminados", removed)
    return {
        "eliminados": removed,
        "timestamp": datetime.now(UTC).isoformat(),
    }
