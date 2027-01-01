# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Tracked Celery tasks (F3).

A task requested by a user is registered in `async_tasks` BEFORE it is sent (`enqueue`),
with a task_id generated here. That way the worker never finds it without a record, and
the periodic cleanup can see the ones that got stuck.

`TrackedTask` is the base class of EVERY task (the app's ``task_cls``):

- on start it adds an attempt in Redis (by task_id and retry number) and in `async_tasks`,
  and moves the record to IN_PROGRESS;
- if the record is already COMPLETED (redelivery of a task that did finish) it returns the
  stored result without repeating the work;
- if Celery redelivered it more than ``CELERY_MAX_REENTREGAS`` times (the worker died on
  each attempt) it marks it explicitly as an error and does not run it;
- on finishing it marks COMPLETED or FAILED (before Celery stores the result) and, on
  failure, moves the domain record linked to the same task_id (`audit_runs`,
  `calibrations`) to `error`.

F13: each task travels with the organization context of whoever enqueues it (headers
``aq_*``) and runs in it; beat tasks run in system mode (`task_context`).

The cleanup of the tasks left without an answer lives in
`api.tasks.maintenance_tasks.clean_stuck_tasks`.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from celery import Task
from celery.exceptions import Ignore, Reject, Retry
from celery.signals import before_task_publish
from sqlalchemy import text

from api.core import rls

logger = logging.getLogger(__name__)

# Statuses of async_tasks (existing vocabulary: the frontend reads them as they are)
PENDING = "PENDIENTE"
IN_PROGRESS = "IN_PROGRESS"
COMPLETED = "COMPLETED"
FAILED = "FAILED"
OPEN_STATUSES = ("PENDIENTE", "PENDING", "IN_PROGRESS")

_COUNTER_TTL_S = 3 * 24 * 3600


class AbandonedTask(RuntimeError):
    """The task was redelivered too many times: the worker died on each attempt."""


def max_redeliveries() -> int:
    return int(os.getenv("CELERY_MAX_REENTREGAS", "2"))


def _engine():
    from api.core.database import engine

    return engine


@lru_cache(maxsize=2)
def _redis_client(url: str):
    import redis

    return redis.Redis.from_url(url, socket_timeout=5)


def _redis():
    """The process's Redis client (S0, P2-03): one per URL, not a new pool in each task.

    redis-py discards the connections inherited after a fork, so the worker's children
    (prefork) open their own.
    """
    from core.config import settings

    return _redis_client(settings.redis_url)


def _json(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return json.dumps(value, default=str)
    except TypeError, ValueError:
        return json.dumps({"valor": str(value)})


# ─── Registration and enqueueing ────────────────────────────────────────────


def register(db, task_id: str, name: str, kind: str, reference_id: int, network_id: int | None) -> None:
    """Inserts the PENDIENTE record of a task. A repeated task_id is not duplicated."""
    from core.celery_app import task_limit

    db.execute(
        text("""
        INSERT INTO async_tasks (id, task_type, reference_id, network_id, status,
                                  task_name, time_limit_s)
        VALUES (:id, :type, :ref, :mun, 'PENDIENTE', :name, :lim)
        ON CONFLICT (id) DO NOTHING
    """),
        {
            "id": task_id,
            "type": kind,
            "ref": reference_id,
            "mun": network_id,
            "name": name,
            "lim": task_limit(name),
        },
    )


def enqueue(
    db,
    name: str,
    *,
    kind: str,
    reference_id: int,
    network_id: int | None,
    args: Iterable | None = None,
    kwargs: dict | None = None,
    task_id: str | None = None,
    before_send=None,
) -> str:
    """
    Registers the task in async_tasks, commits and sends it to Celery.

    `task_routes` decides the queue (the only source of truth). ``before_send`` receives the
    task_id so the link with a domain record (e.g. ``audit_runs.task_id``) is stored in the
    same transaction. If the broker fails, the record ends as FAILED and the exception
    propagates.
    """
    from core.celery_app import celery_app

    tid = task_id or str(uuid.uuid4())
    register(db, tid, name, kind, reference_id, network_id)
    if before_send is not None:
        before_send(tid)
    db.commit()
    try:
        celery_app.send_task(name, args=list(args or []), kwargs=dict(kwargs or {}), task_id=tid)
    except Exception as exc:
        db.rollback()
        mark_error(tid, f"No se pudo encolar la tarea: {exc}")
        raise
    return tid


# ─── Status transitions ─────────────────────────────────────────────────────


def _begin(task_id: str, name: str) -> dict | None:
    with _engine().begin() as conn:
        row = (
            conn.execute(
                text("""
            UPDATE async_tasks
               SET status = CASE WHEN status = 'COMPLETED' THEN status ELSE 'IN_PROGRESS' END,
                   attempts = attempts + 1,
                   started_at = CASE WHEN status = 'COMPLETED' THEN started_at ELSE NOW() END,
                   task_name = COALESCE(task_name, :name),
                   error = CASE WHEN status = 'COMPLETED' THEN error ELSE NULL END,
                   updated_at = NOW()
             WHERE id = :id
         RETURNING status, result, attempts
        """),
                {"id": task_id, "name": name},
            )
            .mappings()
            .first()
        )
    return dict(row) if row else None


def mark_completed(task_id: str, result: Any) -> None:
    with _engine().begin() as conn:
        conn.execute(
            text("""
            UPDATE async_tasks
               SET status = 'COMPLETED', result = CAST(:res AS JSONB), error = NULL,
                   updated_at = NOW()
             WHERE id = :id
        """),
            {"id": task_id, "res": _json(result)},
        )


def mark_error(task_id: str, message: str) -> None:
    """FAILED in async_tasks and `error` in the domain record with that task_id."""
    msg = (message or "Error sin detalle")[:2000]
    with _engine().begin() as conn:
        conn.execute(
            text("""
            UPDATE async_tasks SET status = 'FAILED', error = :e, updated_at = NOW()
             WHERE id = :id AND status <> 'COMPLETED'
        """),
            {"id": task_id, "e": msg},
        )
        mark_domain_error(conn, task_id, msg)


def mark_domain_error(conn, task_id: str, message: str) -> None:
    """Moves the open audit, calibration, visit plan and assistant records of the task_id to `error`."""
    projects = (
        conn.execute(
            text("""
        UPDATE audit_runs SET status = 'error', error = :e, completed_at = NOW()
         WHERE task_id = :t AND status IN ('pendiente', 'ejecutando')
     RETURNING project_id
    """),
            {"t": task_id, "e": message},
        )
        .scalars()
        .all()
    )
    if projects:
        conn.execute(
            text("""
            UPDATE audit_projects SET status = 'error'
             WHERE id = ANY(:ids) AND status = 'auditando'
        """),
            {"ids": list(projects)},
        )
    conn.execute(
        text("""
        UPDATE calibrations SET status = 'error', completed_at = NOW()
         WHERE task_id = :t AND status = 'ejecutando'
    """),
        {"t": task_id},
    )
    # F12: a visit plan whose simulation did not finish is left as "Sin simulación para esa hora" with the reason
    # (never an estimated value).
    conn.execute(
        text("""
        UPDATE visit_plans SET simulation_status = 'error', simulation_error = :e
         WHERE simulation_task_id = :t AND simulation_status IN ('pendiente', 'ejecutando')
    """),
        {"t": task_id, "e": message},
    )
    # E3a: a question whose worker died or never took it. Only a code is stored, never the message of the error.
    conn.execute(
        text("""
        UPDATE assistant_messages
           SET status = 'fallida', reason = 'interrumpida', completed_at = NOW(), resume_state = NULL
         WHERE task_id = :t AND status IN ('en_cola', 'en_curso')
    """),
        {"t": task_id},
    )


def _count_execution(task_id: str, retry: int) -> int | None:
    """Runs of this task_id in this retry (Redis). None if Redis fails."""
    key = f"aq:celery:ejecuciones:{task_id}:{retry}"
    try:
        cli = _redis()
        n = cli.incr(key)
        cli.expire(key, _COUNTER_TTL_S)
        return int(n)
    except Exception as exc:  # without Redis there is no broker either: do not block the task
        logger.warning("[TAREAS] No se pudo contar la ejecución de %s: %s", task_id, exc, exc_info=True)
        return None


def _failed_result(retval: Any) -> str | None:
    """Some tasks return {'estado': 'error', 'mensaje': ...} instead of raising."""
    if isinstance(retval, dict) and retval.get("estado") in ("error", "simulacion_fallida"):
        return str(retval.get("mensaje") or retval.get("error") or "La tarea terminó con error")
    return None


# ─── Organization context (F13, ADR 0016) ───────────────────────────────────


@before_task_publish.connect
def _attach_context(sender=None, headers=None, **_kwargs) -> None:
    """Every published task carries the organization context of whoever enqueues it."""
    if headers is None:
        return
    c = rls.current()
    if c.mode != "cerrado" and "aq_modo" not in headers:
        headers.update({k: v for k, v in c.headers().items() if v is not None})


def task_context(task: Task) -> rls.Context:
    """
    Context a task runs in: the one in its headers; without one, system mode for beat
    tasks (they go through every organization) and the process's for the rest (closed in the
    workers: it fails closed).
    """
    request = task.request
    headers = {k: getattr(request, k, None) for k in rls.CLOSED.headers()}
    if not headers["aq_modo"] and isinstance(getattr(request, "headers", None), dict):
        headers = {k: request.headers.get(k) for k in headers}
    c = rls.from_headers(headers)
    if c is not None:
        return c
    from core.celery_app import SYSTEM_TASKS

    if task.name in SYSTEM_TASKS:
        return rls.SYSTEM
    return rls.current()


class TrackedTask(Task):
    """Base of every task: status, attempts, idempotency and explicit error."""

    def __call__(self, *args, **kwargs):
        task_id = getattr(self.request, "id", None)
        if not task_id:  # called directly as a function (tests): no tracking
            return super().__call__(*args, **kwargs)
        # F13: the whole task (also its tracking in async_tasks) in its organization
        with rls.context(task_context(self)):
            return self._run_tracked(task_id, *args, **kwargs)

    def _run_tracked(self, task_id: str, *args, **kwargs):
        retry = int(getattr(self.request, "retries", 0) or 0)
        executions = _count_execution(task_id, retry)

        log_entry = None
        try:
            log_entry = _begin(task_id, self.name)
        except Exception as exc:
            logger.warning("[TAREAS] No se pudo registrar el inicio de %s: %s", task_id, exc, exc_info=True)

        if log_entry and log_entry["status"] == COMPLETED:
            logger.info("[TAREAS] %s (%s) ya estaba completada: no se repite", self.name, task_id)
            return log_entry["result"]

        if executions is not None and executions > 1 + max_redeliveries():
            message = (
                f"Tarea abandonada: el worker se detuvo en {executions - 1} intentos "
                f"seguidos. No se reintenta más; revise el worker y vuelva a lanzarla."
            )
            logger.error("[TAREAS] %s (%s): %s", self.name, task_id, message)
            self._record_error(task_id, f"TareaAbandonada: {message}")
            raise AbandonedTask(message)

        if executions and executions > 1:
            logger.warning(
                "[TAREAS] %s (%s): reentrega n.º %d tras perder el worker", self.name, task_id, executions - 1
            )

        # The end is recorded HERE, before Celery stores the result in the backend. If the process dies between the two
        # steps, Celery sees no SUCCESS, redelivers the message, and the redelivery finds the record COMPLETED. (With
        # on_success, a process that died right after storing SUCCESS left the record IN_PROGRESS forever.)
        try:
            result = super().__call__(*args, **kwargs)
        except Retry, Ignore, Reject:
            raise
        except BaseException as exc:
            self._record_error(task_id, f"{type(exc).__name__}: {exc}")
            raise
        failure = _failed_result(result)
        if failure:
            _record(mark_error, task_id, failure)
        else:
            _record(mark_completed, task_id, result)
        return result

    def _record_error(self, task_id: str, message: str) -> None:
        """Stores the error before Celery does and notes it so `on_failure` does not write it again."""
        self.request.aq_error_registrado = _record(mark_error, task_id, message)

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        # Failures outside the run (e.g. the worker died) or when __call__ could not record the error. What is already
        # recorded is not repeated (S0, P2-07).
        if getattr(self.request, "aq_error_registrado", False):
            return
        with rls.context(task_context(self)):
            _record(mark_error, task_id, f"{type(exc).__name__}: {exc}")


def _record(function, task_id: str, value: Any) -> bool:
    """Writes the task's status; False if it could not."""
    try:
        function(task_id, value)
        return True
    except Exception as exc:  # tracking never brings the task down
        logger.warning("[TAREAS] No se pudo registrar el estado de %s: %s", task_id, exc, exc_info=True)
        return False
