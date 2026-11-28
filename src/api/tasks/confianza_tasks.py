# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Recalculo de confianza hidraulica por nodo (cola simulacion_batch: usa WNTR)."""
import logging

from celery import shared_task
from sqlalchemy import text

from api.core.database import SessionLocal
from api.services.confianza import recalcular_confianza

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.confianza_tasks.recalcular_confianza_task")
def recalcular_confianza_task(municipio_id: int, con_banda: bool = True) -> dict:
    from src.epanet.simulator import get_default_inp_path

    with SessionLocal() as db:
        codigo = db.execute(
            text("SELECT codigo FROM municipios WHERE id = :m"), {"m": municipio_id}
        ).scalar()
        if not codigo:
            raise ValueError(f"Municipio {municipio_id} no encontrado")
        resultado = recalcular_confianza(
            db, municipio_id, str(get_default_inp_path(codigo)), con_banda=con_banda
        )
    logger.info("[CONFIANZA] municipio=%s %s", municipio_id, resultado["conteo"])
    return resultado
