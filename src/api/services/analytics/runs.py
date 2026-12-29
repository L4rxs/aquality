# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Runs of the analytics tasks of a network: one at a time per kind, registered in `async_tasks`."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from core.tracked_task import COMPLETED, OPEN_STATUSES, enqueue


def refuse_if_running(db: Session, kind: str, network_id: int, message: str) -> None:
    """409 with ``message`` if the network has an open task of that kind."""
    # Two requests at the same time: the second one waits and finds the task of the first
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:kind), :network)"), {"kind": kind, "network": network_id})
    is_running = db.execute(
        text("""
        SELECT 1 FROM async_tasks
         WHERE task_type = :kind AND network_id = :network AND status = ANY(:open) LIMIT 1
    """),
        {"kind": kind, "network": network_id, "open": list(OPEN_STATUSES)},
    ).first()
    if is_running:
        raise DomainError(409, message)


def enqueue_run(db: Session, task_name: str, kind: str, network_id: int) -> str:
    """Registers and sends the task; it commits, which releases the lock of `refuse_if_running`."""
    return enqueue(
        db, task_name, kind=kind, reference_id=network_id, network_id=network_id, kwargs={"network_id": network_id}
    )


def last_result(db: Session, kind: str, network_id: int) -> tuple[datetime | None, dict[str, Any]]:
    """When the last completed task of that kind finished and what it returned; (None, {}) if there is none."""
    row = db.execute(
        text("""
        SELECT updated_at, result FROM async_tasks
         WHERE task_type = :kind AND network_id = :network AND status = :completed
         ORDER BY updated_at DESC, id LIMIT 1
    """),
        {"kind": kind, "network": network_id, "completed": COMPLETED},
    ).first()
    return (row.updated_at, row.result or {}) if row else (None, {})
