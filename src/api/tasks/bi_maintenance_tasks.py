# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tareas de mantenimiento para BI."""

import logging

from sqlalchemy import text

from api.core.database import engine
from core.celery_app import celery_app

logger = logging.getLogger(__name__)

VISTAS_BI = (
    "mv_kpis_diarios_por_municipio",
    "mv_ianc_por_sector_diario",
    "mv_calidad_agua_resumen",
    "mv_alertas_por_tipo_semana",
    "mv_consumo_facturado_mensual",
    "mv_riesgo_tuberias",
)


@celery_app.task(name="api.tasks.bi_maintenance_tasks.vacuum_analyze_bi")
def vacuum_analyze_bi() -> str:
    """
    VACUUM ANALYZE de las vistas materializadas de BI (semanal).

    VACUUM no puede correr dentro de una transacción, así que esta es la única
    tarea que no usa `sesion_de_tarea`: toma una conexión del mismo *engine*
    en modo AUTOCOMMIT. Una vista que falle se registra y no detiene las demás.
    """
    hechas = 0
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for vista in VISTAS_BI:  # nombres fijos de esta lista, nunca del usuario
            try:
                conn.execute(text(f"VACUUM ANALYZE {vista}"))
                hechas += 1
            except Exception:
                logger.exception("No se pudo hacer VACUUM ANALYZE de la vista %s", vista)
    return f"VACUUM ANALYZE completado para {hechas} de {len(VISTAS_BI)} vistas"
