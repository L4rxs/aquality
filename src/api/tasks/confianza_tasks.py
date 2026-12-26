# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Recalculo de confianza hidraulica por nodo (cola simulacion_batch: usa WNTR)."""

import logging

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea
from api.services.confianza import recalcular_confianza

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.confianza_tasks.recalcular_confianza_task")
def recalcular_confianza_task(red_id: int, con_banda: bool = True) -> dict:
    from epanet.simulator import get_default_inp_path

    with sesion_de_tarea() as db:
        codigo = db.execute(text("SELECT code AS codigo FROM networks WHERE id = :m"), {"m": red_id}).scalar()
        if not codigo:
            raise ValueError(f"Red {red_id} no encontrado")
        resultado = recalcular_confianza(db, red_id, str(get_default_inp_path(codigo)), con_banda=con_banda)
    logger.info("[CONFIANZA] red=%s %s etapas (s) %s", red_id, resultado["conteo"], resultado.get("etapas_s"))
    return resultado
