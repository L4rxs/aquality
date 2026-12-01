# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Auditoría normativa de proyectos (cola aislada 'auditoria': WNTR, concurrency=1)."""

import logging

from celery import shared_task

from api.core.database import sesion_de_tarea
from api.services.auditoria.servicio import ejecutar_run

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.auditoria_tasks.ejecutar_auditoria_task")
def ejecutar_auditoria_task(run_id: int) -> dict:
    with sesion_de_tarea() as db:
        return ejecutar_run(db, run_id)
