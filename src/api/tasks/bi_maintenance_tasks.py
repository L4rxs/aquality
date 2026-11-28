# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tareas de mantenimiento para BI."""

import logging

from sqlalchemy import text

from api.core.database import SessionLocal
from core.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="api.tasks.bi_maintenance_tasks.vacuum_analyze_bi")
def vacuum_analyze_bi():
    """VACUUM ANALYZE de vistas materializadas (semanal)."""
    vistas = [
        "mv_kpis_diarios_por_municipio",
        "mv_ianc_por_sector_diario",
        "mv_calidad_agua_resumen",
        "mv_alertas_por_tipo_semana",
        "mv_consumo_facturado_mensual",
        "mv_riesgo_tuberias",
    ]

    with SessionLocal() as db:
        for vista in vistas:
            # VACUUM ANALYZE no puede correr dentro de transacción,
            # pero en SQLAlchemy al usar db.execute se envuelve en transacción.
            # Para VACUUM se requiere autocommit isolation level
            # db.commit()
            connection = db.connection()
            connection.execution_options(isolation_level="AUTOCOMMIT")
            try:
                # Directamente sobre el connection, ya que db.execute envuelve
                db.get_bind().execute(text(f"VACUUM ANALYZE {vista}").execution_options(autocommit=True))
            except Exception:
                # Try via standard execute just in case engine is already autocommit
                logger.warning("VACUUM ANALYZE directo falló; se reintenta con la sesión", exc_info=True)
                try:
                    db.execute(text(f"VACUUM ANALYZE {vista}"))
                    db.commit()
                except Exception:
                    logger.exception("No se pudo hacer VACUUM ANALYZE de la vista %s", vista)

    return f"VACUUM ANALYZE completado para {len(vistas)} vistas"
