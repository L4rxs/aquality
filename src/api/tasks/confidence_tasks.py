# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Recalculation of the hydraulic confidence per node (queue simulation_batch: it uses WNTR)."""

import logging

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from api.services.confidence import recompute_confidence

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.confidence_tasks.recompute_confidence_task")
def recompute_confidence_task(network_id: int, with_band: bool = True) -> dict:
    from epanet.simulator import get_default_inp_path

    with task_session() as db:
        code = db.execute(text("SELECT code AS codigo FROM networks WHERE id = :m"), {"m": network_id}).scalar()
        if not code:
            raise ValueError(f"Red {network_id} no encontrado")
        result = recompute_confidence(db, network_id, str(get_default_inp_path(code)), with_band=with_band)
    logger.info("[CONFIANZA] red=%s %s etapas (s) %s", network_id, result["conteo"], result.get("etapas_s"))
    return result
