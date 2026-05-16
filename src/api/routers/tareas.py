from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from api.deps import get_db
from api.core.security import require_role
from core.celery_app import celery_app
from celery.result import AsyncResult
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/{task_id}")
def get_task_status(
    task_id: str,
    db = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "cuadrilla"]))
):
    """
    Consulta estado de una tarea asíncrona por su task_id.
    Retorna información fusionada desde Celery y PostgreSQL.
    """
    row = db.execute(text("SELECT estado, resultado, error, creado_en FROM tareas_async WHERE id=:id"), {"id": task_id}).fetchone()
    
    # Consultar estado real de Celery
    res = AsyncResult(task_id, app=celery_app)
    
    estado_db = row[0] if row else None
    
    # Mapeo de estado: si Celery no la conoce, usar BD
    state = res.state if res.state != 'PENDING' else (estado_db or 'PENDING')
    
    return {
        "task_id": task_id,
        "state": state,
        "result": res.result if res.ready() else (row[1] if row else None),
        "error": str(res.result) if res.failed() else (row[2] if row else None),
        "progress": res.info.get('progress', 0) if isinstance(res.info, dict) else 0,
        "started_at": row[3].isoformat() if row and row[3] else None,
        "estado_db": estado_db
    }
