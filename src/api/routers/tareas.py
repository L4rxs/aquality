# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import logging

from celery.result import AsyncResult
from fastapi import APIRouter, Depends
from sqlalchemy import text

from api.core.security import require_role
from api.deps import get_db
from core.celery_app import celery_app

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{task_id}")
def get_task_status(
    task_id: str,
    db=Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"])),
):
    """
    Consulta estado de una tarea asíncrona por su task_id.
    Retorna información fusionada desde Celery y PostgreSQL.
    """
    row = db.execute(
        text(
            "SELECT status AS estado, result AS resultado, error, created_at AS creado_en, attempts AS intentos FROM async_tasks WHERE id=:id"
        ),
        {"id": task_id},
    ).fetchone()

    estado_db = row[0] if row else None
    if row is None:
        # F13: el registro está bajo RLS, pero el backend de Celery (Redis) no sabe de
        # organizaciones. Sin registro visible no se consulta: una tarea de otra
        # organización (o una aún no registrada) se ve como pendiente y sin datos.
        return {
            "task_id": task_id,
            "state": "PENDING",
            "result": None,
            "error": None,
            "progress": 0,
            "etapa": None,
            "mensaje": None,
            "started_at": None,
            "estado_db": None,
            "intentos": None,
        }

    if estado_db == "COMPLETED":
        # F24c (D-M2-7): la base ya tiene el resultado completo (TareaRastreada lo guarda
        # antes que Celery). No se vuelve a leer y decodificar de Redis una segunda copia
        # (el cierre de una red de 5.000 nudos pesa varios MB) en cada consulta.
        return {
            "task_id": task_id,
            "state": "SUCCESS",
            "result": row[1],
            "error": row[2],
            "progress": 100,
            "etapa": None,
            "mensaje": None,
            "started_at": row[3].isoformat() if row[3] else None,
            "estado_db": estado_db,
            "intentos": row[4],
        }

    # Consultar estado real de Celery. Si el meta del backend está corrupto
    # (ej: FAILURE manual sin exc_type), caer al estado de la BD en vez de 500.
    try:
        res = AsyncResult(task_id, app=celery_app)
        state = res.state if res.state != "PENDING" else (estado_db or "PENDING")
        ready = res.ready()
        result = res.result if ready else (row[1] if row else None)
        try:
            failed = res.failed()
        except Exception:
            logger.warning("Meta de Celery ilegible al consultar si la tarea falló; se usa la base", exc_info=True)
            failed = estado_db == "FAILED"
        error = str(res.result) if failed else (row[2] if row else None)
        info = res.info
        progress = info.get("progress", 0) if isinstance(info, dict) else 0
        etapa = info.get("etapa") if isinstance(info, dict) and not ready else None
        mensaje = info.get("mensaje") if isinstance(info, dict) and not ready else None
    except Exception as exc:
        logger.warning(f"Meta de Celery ilegible para tarea {task_id}, usando BD: {exc}", exc_info=True)
        state = estado_db or "PENDING"
        result = row[1] if row else None
        error = row[2] if row else None
        progress = 0
        etapa = mensaje = None

    # F3: la base manda cuando ya cerró la tarea. Si el worker murió, Celery
    # se queda en STARTED; la limpieza periódica (o el límite de reentregas)
    # deja el registro en FAILED con el motivo, y eso es lo que se informa.
    if estado_db == "FAILED" and state not in ("SUCCESS", "FAILURE"):
        state, error = "FAILURE", row[2]
    elif estado_db == "COMPLETED" and state in ("PENDING", "STARTED", "RETRY"):
        state, result = "SUCCESS", row[1]

    return {
        "task_id": task_id,
        "state": state,
        "result": result,
        "error": error,
        "progress": 100 if state == "SUCCESS" else progress,
        "etapa": etapa,
        "mensaje": mensaje,
        "started_at": row[3].isoformat() if row and row[3] else None,
        "estado_db": estado_db,
        "intentos": row[4] if row else None,
    }
