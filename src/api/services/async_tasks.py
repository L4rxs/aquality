# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Records of the asynchronous tasks (table ``async_tasks``, written by ``core.tracked_task``)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def get_record(db: Session, task_id: str) -> Any | None:
    """Row of the task visible to the user (RLS): status, result, error, created_at and attempts; None if there is none."""
    return db.execute(
        text("SELECT status, result, error, created_at, attempts FROM async_tasks WHERE id = :id"), {"id": task_id}
    ).fetchone()
