# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Maintenance tasks for BI."""

from api.core import bi_views
from core.celery_app import celery_app


@celery_app.task(name="api.tasks.bi_maintenance_tasks.vacuum_analyze_bi")
def vacuum_analyze_bi() -> str:
    """VACUUM ANALYZE of the BI materialized views (weekly). A view that fails is logged."""
    done_items = len(bi_views.BI_VIEWS) - len(bi_views.vacuum())
    return f"VACUUM ANALYZE completado para {done_items} de {len(bi_views.BI_VIEWS)} vistas"
