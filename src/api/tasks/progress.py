# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Real progress of long tasks (F24b).

Each task reports the stage it starts and the percentage done, with stages that match real work
(reading the model, simulating, building the PDF…), never a timer. ``GET /api/v1/tareas/{id}``
returns ``progress``, ``etapa`` and ``mensaje`` and the interface draws them in ``BarraProgreso``.

It is tolerant: without a Celery task (direct call in tests) it does nothing, and a failure when
writing the state does not interrupt the work.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def report(task: Any, percentage: int, stage: str, message: str) -> None:
    """Publishes ``{progress, etapa, mensaje}`` in the task's ``IN_PROGRESS`` state."""
    if task is None or not getattr(getattr(task, "request", None), "id", None):
        return
    try:
        task.update_state(
            state="IN_PROGRESS",
            meta={"progress": max(0, min(100, int(percentage))), "etapa": stage, "mensaje": message},
        )
    except Exception:  # the progress is informative: it must never bring the task down
        logger.warning("No se pudo publicar el progreso de la tarea (%s)", stage, exc_info=True)
