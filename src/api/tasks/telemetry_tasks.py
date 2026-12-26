# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Tareas Celery de Telemetría IoT/SCADA
Fecha: 2026-05-14
Versión: 7.0.0
Dependencias: celery, sqlalchemy, api.core.database

Descripción:
  Tareas periódicas para el pipeline de telemetría:

  1. Agregación: telemetry_raw → telemetry_averages (ventanas 5min con date_bin PG14+)
  2. Fusión Gemelo-Sensor: compara promedios medidos vs simulación más reciente
  3. Alertas por desviación: si |delta| > 15% → INSERT en tabla alertas tipo 'desviacion_telemetria'
  4. Limpieza: elimina datos crudos > 7 días de antigüedad

  Cola: general (celery-general, concurrency=4). NUNCA usar queue 'simulacion'.
  Patrón SQL: text() + dict. JOINs con nodos siempre con PK compuesta (red_id, id).
  Timezone: todo en UTC.
"""

# =============================================================================
# 1. IMPORTS (Orden estricto: stdlib → third-party → locales)
# =============================================================================

import logging
from datetime import UTC, datetime

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea

logger = logging.getLogger(__name__)


# =============================================================================
# 2. TAREA: Agregar + Fusionar + Alertas por Desviación
# =============================================================================


@shared_task(name="api.tasks.telemetry_tasks.agregar_fusionar_telemetria")
def agregar_fusionar_telemetria():
    """
    Pipeline periódico (cada 5 min vía Celery Beat):

    Paso 1 — Agregación:
        Agrupa telemetry_raw (últimos 10 min, calidad='valido')
        en ventanas fijas de 5 min usando date_bin() (PG14+).
        Inserta promedios en telemetry_averages.

    Paso 2 — Fusión Gemelo-Sensor:
        Compara promedios medidos (telemetry_averages, última hora)
        con la simulación más reciente (simulation_results).
        Usa LEFT JOIN LATERAL para evitar queries N+1.

    Paso 3 — Alertas por desviación:
        Si |medido - simulado| / simulado > 15% → inserta alerta
        tipo 'desviacion_telemetria', severidad 'alta'.

    Returns:
        dict: {"agregados": "ok", "alertas_desviacion": N}
    """
    logger.info("[TELEMETRIA] Iniciando agregación + fusión...")

    with sesion_de_tarea() as db:
        # -----------------------------------------------------------------
        # PASO 1: Agregar raw → promedios (ventanas fijas 5 min, date_bin)
        # -----------------------------------------------------------------
        # date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') crea
        # tumbling windows alineadas. Prohibido date_trunc-interval por solapamiento.
        # Solo datos calidad='valido' de los últimos 10 min (margen de seguridad).
        # 7.5-hardening: UPSERT Idempotente
        db.execute(
            text("""
            INSERT INTO telemetry_averages
                (network_id, node_id, window_start, window_end,
                 sensor_type, mean_value, min_value, max_value, samples)
            SELECT
                network_id,
                node_id,
                date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') AS v_ini,
                date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') + INTERVAL '5 minutes' AS v_fin,
                sensor_type,
                AVG(value),
                MIN(value),
                MAX(value),
                COUNT(*)
            FROM telemetry_raw
            WHERE timestamp > NOW() - INTERVAL '10 minutes'
              AND data_quality = 'valido'
            GROUP BY network_id, node_id, v_ini, v_fin, sensor_type
            ON CONFLICT (network_id, node_id, sensor_type, window_start) DO UPDATE SET
                mean_value = EXCLUDED.mean_value,
                min_value = EXCLUDED.min_value,
                max_value = EXCLUDED.max_value,
                samples = EXCLUDED.samples
        """)
        )
        db.commit()
        logger.info("[TELEMETRIA] Paso 1: Agregación completada.")

        # -----------------------------------------------------------------
        # PASO 2: Fusión gemelo-sensor (presión: medido vs simulado)
        # -----------------------------------------------------------------
        # JOIN por (red, nodo, hora): cada promedio medido se compara
        # con la presión simulada de su misma hora.
        # Solo tipo_sensor='presion' (la variable comparable con simulation_results.presion).
        alertas = 0

        rows = db.execute(
            text("""
            SELECT
                p.network_id AS red_id,
                p.node_id AS nodo_id,
                p.mean_value AS medido,
                r.pressure    AS simulado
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

        # -----------------------------------------------------------------
        # PASO 3: Alertas por desviación > 15%
        # -----------------------------------------------------------------
        alert_params = []
        for row in rows:
            if row.simulado and row.simulado > 0:
                delta_pct = abs(row.medido - row.simulado) / row.simulado * 100
                if delta_pct > 15:
                    alert_params.append(
                        {
                            "m": row.red_id,
                            "n": row.nodo_id,
                            "desc": (
                                f"Desviación {delta_pct:.1f}% (medido:{row.medido:.2f} simulado:{row.simulado:.2f})"
                            ),
                        }
                    )

        # Batch insert de alertas (evitar loop unitario con INSERT individual)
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
            alertas = len(alert_params)

        db.commit()

    logger.info("[TELEMETRIA] ✅ Completado: alertas_desviacion=%d", alertas)
    return {"agregados": "ok", "alertas_desviacion": alertas}


# =============================================================================
# 3. TAREA: Limpieza de datos crudos (retención 7 días)
# =============================================================================


@shared_task(name="api.tasks.telemetry_tasks.limpiar_telemetria_raw")
def limpiar_telemetria_raw():
    """
    Elimina registros de telemetry_raw con más de 7 días de antigüedad.

    Ejecutar diariamente vía Celery Beat.
    Los datos relevantes ya fueron agregados en telemetry_averages (retención 2 años).

    Returns:
        dict: {"eliminados": N, "timestamp": "ISO-8601"}
    """
    logger.info("[TELEMETRIA] Limpieza de datos crudos > 7 días...")

    with sesion_de_tarea() as db:
        result = db.execute(
            text("""
            DELETE FROM telemetry_raw
            WHERE timestamp < NOW() - INTERVAL '7 days'
        """)
        )
        eliminados = result.rowcount
        db.commit()

    logger.info("[TELEMETRIA] ✅ Limpieza: %d registros eliminados", eliminados)
    return {
        "eliminados": eliminados,
        "timestamp": datetime.now(UTC).isoformat(),
    }
