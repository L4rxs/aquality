# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import logging

from celery.result import AsyncResult
from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder

from api.core.security import require_role
from api.core.stored_json import to_api
from api.deps import get_db
from api.schemas.tool_endpoint_contracts import TaskStatusOut
from api.services import async_tasks
from core.celery_app import celery_app

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{task_id}", response_model=TaskStatusOut)
def get_task_status(
    task_id: str,
    db=Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"])),
):
    """
    Consulta estado de una tarea asíncrona por su task_id.
    Retorna información fusionada desde Celery y PostgreSQL.
    """
    row = async_tasks.get_record(db, task_id)

    db_status = row[0] if row else None
    if row is None:
        # F13: the record is under RLS, but the Celery backend (Redis) knows nothing about organizations. Without a
        # visible record it is not queried: a task of another organization (or one not recorded yet) shows as pending
        # and with no data.
        return {
            "task_id": task_id,
            "state": "PENDING",
            "result": None,
            "error": None,
            "progress": 0,
            "stage": None,
            "message": None,
            "started_at": None,
            "db_status": None,
            "attempts": None,
        }

    if db_status == "COMPLETED":
        # F24c (D-M2-7): the database already has the full result (TrackedTask stores it before Celery). A second copy
        # is not read and decoded from Redis again on every query (the shutdown of a 5,000-node network weighs several
        # MB).
        return {
            "task_id": task_id,
            "state": "SUCCESS",
            "result": to_api(row[1]),
            "error": row[2],
            "progress": 100,
            "stage": None,
            "message": None,
            "started_at": row[3].isoformat() if row[3] else None,
            "db_status": db_status,
            "attempts": row[4],
        }

    # Actual state in Celery. If the backend's metadata is corrupt (e.g. a manual FAILURE without exc_type), fall back
    # to the state in the database instead of a 500.
    try:
        res = AsyncResult(task_id, app=celery_app)
        state = res.state if res.state != "PENDING" else (db_status or "PENDING")
        ready = res.ready()
        result = res.result if ready else (row[1] if row else None)
        try:
            failed = res.failed()
        except Exception:
            logger.warning("Meta de Celery ilegible al consultar si la tarea falló; se usa la base", exc_info=True)
            failed = db_status == "FAILED"
        error = str(res.result) if failed else (row[2] if row else None)
        info = res.info
        progress = info.get("progress", 0) if isinstance(info, dict) else 0
        stage = info.get("stage") if isinstance(info, dict) and not ready else None
        message = info.get("message") if isinstance(info, dict) and not ready else None
    except Exception as exc:
        logger.warning(f"Meta de Celery ilegible para tarea {task_id}, usando BD: {exc}", exc_info=True)
        state = db_status or "PENDING"
        result = row[1] if row else None
        error = row[2] if row else None
        progress = 0
        stage = message = None

    # F3: the database rules once it has closed the task. If the worker died, Celery stays in STARTED; the periodic
    # cleanup (or the redelivery limit) leaves the record in FAILED with the reason, and that is what is reported.
    if db_status == "FAILED" and state not in ("SUCCESS", "FAILURE"):
        state, error = "FAILURE", row[2]
    elif db_status == "COMPLETED" and state in ("PENDING", "STARTED", "RETRY"):
        state, result = "SUCCESS", row[1]

    # A task that ended in an exception has the exception itself as its Celery result: the reason goes in ``error``.
    if isinstance(result, BaseException):
        result = {}

    return {
        "task_id": task_id,
        "state": state,
        "result": jsonable_encoder(to_api(result)),
        "error": error,
        "progress": 100 if state == "SUCCESS" else progress,
        "stage": stage,
        "message": message,
        "started_at": row[3].isoformat() if row and row[3] else None,
        "db_status": db_status,
        "attempts": row[4] if row else None,
    }
