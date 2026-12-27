# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Celery task to refresh the BI materialized views."""

from api.core import bi_views
from core.celery_app import celery_app


@celery_app.task(name="api.tasks.bi_refresh_tasks.refresh_bi_views")
def refresh_bi_views() -> str:
    """Refreshes every BI view (hourly). If one fails, the task fails too: old figures must not go unnoticed."""
    if failed := bi_views.refresh():
        raise RuntimeError(f"No se pudieron refrescar las vistas de reportes: {', '.join(failed)}")
    return f"{len(bi_views.BI_VIEWS)} vistas de reportes refrescadas"
