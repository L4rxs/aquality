# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tareas Celery para refrescar vistas materializadas de BI."""

import logging
from datetime import UTC, datetime

from sqlalchemy import text

from api.core.database import sesion_de_tarea
from core.celery_app import celery_app

logger = logging.getLogger(__name__)

VISTAS_MATERIALIZADAS = [
    "mv_kpis_diarios_por_municipio",
    "mv_ianc_por_sector_diario",
    "mv_calidad_agua_resumen",
    "mv_alertas_por_tipo_semana",
    "mv_consumo_facturado_mensual",
    "mv_riesgo_tuberias",
]


@celery_app.task(name="api.tasks.bi_refresh_tasks.refrescar_vistas_bi")
def refrescar_vistas_bi():
    """Refresca todas las vistas materializadas de BI."""
    resultados = []
    ts = datetime.now(UTC)

    with sesion_de_tarea() as db:
        for vista in VISTAS_MATERIALIZADAS:
            try:
                # CONCURRENTLY requiere índice único (ya creado en SQL)
                db.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {vista}"))
                db.commit()
                resultados.append(f"{vista}: OK")
            except Exception as e:
                logger.warning("No se pudo refrescar una vista materializada de BI", exc_info=True)
                db.rollback()
                resultados.append(f"{vista}: ERROR - {str(e)}")

    return f"Refresh completado {ts.isoformat()}: {' | '.join(resultados)}"
