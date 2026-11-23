"""Auditoría normativa de proyectos (cola aislada 'auditoria': WNTR, concurrency=1)."""
import logging

from celery import shared_task

from api.core.database import SessionLocal
from api.services.auditoria.servicio import ejecutar_run

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.auditoria_tasks.ejecutar_auditoria_task", time_limit=1800, soft_time_limit=1700)
def ejecutar_auditoria_task(run_id: int) -> dict:
    with SessionLocal() as db:
        return ejecutar_run(db, run_id)
