# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Regulatory audit of projects (isolated 'audit' queue: WNTR, concurrency=1)."""

import logging

from celery import shared_task

from api.core.database import task_session
from api.services.audit.service import execute_run

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.audit_tasks.run_audit_task")
def run_audit_task(run_id: int) -> dict:
    with task_session() as db:
        return execute_run(db, run_id)
