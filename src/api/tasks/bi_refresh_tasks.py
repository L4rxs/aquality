# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Celery tasks to refresh the BI materialized views."""

import logging
from datetime import UTC, datetime

from sqlalchemy import text

from api.core.database import task_session
from core.celery_app import celery_app

logger = logging.getLogger(__name__)

MATERIALIZED_VIEWS = [
    "mv_kpis_diarios_por_red",
    "mv_ianc_por_sector_diario",
    "mv_calidad_agua_resumen",
    "mv_alertas_por_tipo_semana",
    "mv_consumo_facturado_mensual",
    "mv_riesgo_tuberias",
]


@celery_app.task(name="api.tasks.bi_refresh_tasks.refresh_bi_views")
def refresh_bi_views():
    """Refreshes every BI materialized view."""
    results = []
    ts = datetime.now(UTC)

    with task_session() as db:
        for view_name in MATERIALIZED_VIEWS:
            try:
                # CONCURRENTLY requires a unique index (already created in SQL)
                db.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view_name}"))
                db.commit()
                results.append(f"{view_name}: OK")
            except Exception as e:
                logger.warning("No se pudo refrescar una vista materializada de BI", exc_info=True)
                db.rollback()
                results.append(f"{view_name}: ERROR - {str(e)}")

    return f"Refresh completado {ts.isoformat()}: {' | '.join(results)}"
