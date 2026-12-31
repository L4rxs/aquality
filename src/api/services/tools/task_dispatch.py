# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Idempotent Celery task dispatch helper shared by long-running tools (``G-HER-06``, ``G-HER-09``)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services.tools.base import (
    LaunchedTaskOutput,
    Provenance,
    ToolError,
    deterministic_task_id,
    idempotency_key,
)
from core.tracked_task import FAILED, PENDING, enqueue

logger = logging.getLogger(__name__)

_MAX_RETRY_ATTEMPTS = 25


def dispatch_idempotent_task(
    db: Session,
    *,
    tool_name: str,
    tool_version: str,
    organization_id: int,
    normalized_input: Mapping[str, Any],
    state: Mapping[str, Any],
    celery_task: str,
    kind: str,
    reference_id: int,
    network_id: int,
    task_kwargs: dict[str, Any],
    retry: bool,
    provenance: Provenance,
) -> LaunchedTaskOutput:
    """Enqueues a Celery task once per idempotency key; reuses existing rows unless ``retry=True`` after FAILED.

    ``state`` is everything the result depends on besides the input (model, thresholds, confidence
    levels): when any of it changes, the stored result is no longer valid and a new task is launched.
    """
    # Exclude the `retry` flag itself from the idempotency key so retry advances the attempt index
    key_input = {k: v for k, v in normalized_input.items() if k != "retry"}
    key_input["state"] = {
        **state,
        "engine": provenance.engine_version,
        "model_version_id": provenance.model_version_id,
        "model_sha256": provenance.model_sha256,
    }
    idem = idempotency_key(tool_name, tool_version, organization_id, key_input)

    # Two identical calls at once: the second waits for the first one's record (released by enqueue's commit)
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": idem})
    for attempt in range(_MAX_RETRY_ATTEMPTS):
        tid = deterministic_task_id(idem, attempt=attempt)
        existing = (
            db.execute(
                text("SELECT status FROM async_tasks WHERE id = :id"),
                {"id": tid},
            )
            .mappings()
            .first()
        )
        if existing is not None:
            status = str(existing["status"])
            if retry and status == FAILED:
                continue
            return LaunchedTaskOutput(
                task_id=tid,
                status=status,
                reused=True,
                provenance=provenance,
            )

        try:
            enqueued_id = enqueue(
                db,
                celery_task,
                kind=kind,
                reference_id=reference_id,
                network_id=network_id,
                kwargs=task_kwargs,
                task_id=tid,
            )
        except Exception as exc:
            logger.error("No se pudo encolar la tarea de %s: %s", tool_name, type(exc).__name__)
            raise ToolError("enqueue_failed", f"No se pudo encolar la tarea '{tool_name}'") from exc

        return LaunchedTaskOutput(
            task_id=enqueued_id,
            status=PENDING,
            reused=False,
            provenance=provenance,
        )

    raise ToolError("retry_limit_reached", f"Se alcanzó el límite de reintentos para '{tool_name}'")
