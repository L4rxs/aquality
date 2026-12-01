# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Tareas Celery de Telemetría IoT/SCADA
Fecha: 2026-05-14
Versión: 7.0.0
Dependencias: celery, sqlalchemy, api.core.database

Descripción:
  Tareas periódicas para el pipeline de telemetría:

  1. Agregación: telemetria_raw → telemetria_promedios (ventanas 5min con date_bin PG14+)
  2. Fusión Gemelo-Sensor: compara promedios medidos vs simulación más reciente
  3. Alertas por desviación: si |delta| > 15% → INSERT en tabla alertas tipo 'desviacion_telemetria'
  4. Limpieza: elimina datos crudos > 7 días de antigüedad

  Cola: general (celery-general, concurrency=4). NUNCA usar queue 'simulacion'.
  Patrón SQL: text() + dict. JOINs con nodos siempre con PK compuesta (municipio_id, id).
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
        Agrupa telemetria_raw (últimos 10 min, calidad='valido')
        en ventanas fijas de 5 min usando date_bin() (PG14+).
        Inserta promedios en telemetria_promedios.

    Paso 2 — Fusión Gemelo-Sensor:
        Compara promedios medidos (telemetria_promedios, última hora)
        con la simulación más reciente (resultados_simulacion).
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
            INSERT INTO telemetria_promedios
                (municipio_id, nodo_id, ventana_inicio, ventana_fin,
                 tipo_sensor, valor_prom, valor_min, valor_max, muestras)
            SELECT
                municipio_id,
                nodo_id,
                date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') AS v_ini,
                date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') + INTERVAL '5 minutes' AS v_fin,
                tipo_sensor,
                AVG(valor),
                MIN(valor),
                MAX(valor),
                COUNT(*)
            FROM telemetria_raw
            WHERE timestamp > NOW() - INTERVAL '10 minutes'
              AND calidad_dato = 'valido'
            GROUP BY municipio_id, nodo_id, v_ini, v_fin, tipo_sensor
            ON CONFLICT (municipio_id, nodo_id, tipo_sensor, ventana_inicio) DO UPDATE SET
                valor_prom = EXCLUDED.valor_prom,
                valor_min = EXCLUDED.valor_min,
                valor_max = EXCLUDED.valor_max,
                muestras = EXCLUDED.muestras
        """)
        )
        db.commit()
        logger.info("[TELEMETRIA] Paso 1: Agregación completada.")

        # -----------------------------------------------------------------
        # PASO 2: Fusión gemelo-sensor (presión: medido vs simulado)
        # -----------------------------------------------------------------
        # JOIN por (municipio, nodo, hora): cada promedio medido se compara
        # con la presión simulada de su misma hora.
        # Solo tipo_sensor='presion' (la variable comparable con resultados_simulacion.presion).
        alertas = 0

        rows = db.execute(
            text("""
            SELECT
                p.municipio_id,
                p.nodo_id,
                p.valor_prom AS medido,
                r.presion    AS simulado
            FROM telemetria_promedios p
            -- Cruce temporal exacto (R3): la hora simulada que contiene la
            -- ventana medida, no "la última fila simulada" del nodo.
            LEFT JOIN resultados_simulacion r
                ON r.nodo_id = p.nodo_id
               AND r.municipio_id = p.municipio_id
               AND r.timestamp = date_bin('1 hour', p.ventana_inicio, TIMESTAMPTZ '2000-01-01 00:00:00+00')
            WHERE p.ventana_fin > NOW() - INTERVAL '1 hour'
              AND p.tipo_sensor = 'presion'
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
                            "m": row.municipio_id,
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
                    INSERT INTO alertas
                        (municipio_id, nodo_id, tipo, severidad,
                         descripcion, accion_sugerida, origen)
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
    Elimina registros de telemetria_raw con más de 7 días de antigüedad.

    Ejecutar diariamente vía Celery Beat.
    Los datos relevantes ya fueron agregados en telemetria_promedios (retención 2 años).

    Returns:
        dict: {"eliminados": N, "timestamp": "ISO-8601"}
    """
    logger.info("[TELEMETRIA] Limpieza de datos crudos > 7 días...")

    with sesion_de_tarea() as db:
        result = db.execute(
            text("""
            DELETE FROM telemetria_raw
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
