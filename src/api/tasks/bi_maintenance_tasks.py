# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Maintenance tasks for BI."""

import logging

from sqlalchemy import text

from api.core.database import engine
from core.celery_app import celery_app

logger = logging.getLogger(__name__)

BI_VIEWS = (
    "mv_kpis_diarios_por_red",
    "mv_ianc_por_sector_diario",
    "mv_calidad_agua_resumen",
    "mv_alertas_por_tipo_semana",
    "mv_consumo_facturado_mensual",
    "mv_riesgo_tuberias",
)


@celery_app.task(name="api.tasks.bi_maintenance_tasks.vacuum_analyze_bi")
def vacuum_analyze_bi() -> str:
    """
    VACUUM ANALYZE of the BI materialized views (weekly).

    VACUUM cannot run inside a transaction, so this is the only task that does not use `task_session`:
    it takes a connection of the same *engine* in AUTOCOMMIT mode. A view that fails is logged and does
    not stop the others.
    """
    done_items = 0
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for view_name in BI_VIEWS:  # fixed names from this list, never from the user
            try:
                conn.execute(text(f"VACUUM ANALYZE {view_name}"))
                done_items += 1
            except Exception:
                logger.exception("No se pudo hacer VACUUM ANALYZE de la vista %s", view_name)
    return f"VACUUM ANALYZE completado para {done_items} de {len(BI_VIEWS)} vistas"
