# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.simulacion import SimulacionLanzada, SimulacionOut
from api.services import simulaciones
from core.tracked_task import enqueue

router = APIRouter(prefix="/api/v1", tags=["simulaciones"])


@router.post("/redes/{red_id}/simulate", response_model=SimulacionLanzada)
def api_lanzar_simulacion(
    red_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """
    Lanza la simulación hidráulica de la red y responde de inmediato con el id de la tarea.

    El avance se consulta en `GET /tareas/{task_id}` y el resultado en `/redes/{red_id}/simulations`.
    """
    # F13: solo redes visibles para el usuario (la tarea también corre en su organización)
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :r"), {"r": red_id}).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Red no encontrada")
    # Simulación pedida por un usuario: cola interactiva (la decide task_routes). S0 (P1-02):
    # `encolar` la registra en async_tasks; sin registro, su consulta quedaba en PENDING.
    task_id = enqueue(
        db,
        "tasks.simulation_tasks.simular_red_interactiva",
        kind="simulacion",
        reference_id=red_id,
        network_id=red_id,
        args=[red_id],
    )
    return SimulacionLanzada(message=f"Simulación de la red {red_id} en curso. Tarea: {task_id}.", task_id=task_id)


@router.get("/redes/{red_id}/simulations", response_model=list[SimulacionOut])
def api_listar_ultimas_simulaciones(
    red_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"])),
):
    """Lista las últimas ejecuciones que terminaron para una red."""
    # Un fallo inesperado lo registra y responde `problemas.manejar_no_controlada`, sin detalles internos
    return simulaciones.listar_ultimas(db, red_id)


@router.get("/simulations/{sim_id}/resultados")
def api_obtener_resultados(
    sim_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """Obtiene los resultados en formato bruto para graficación analítica manual desde el registro maestro (sim id)."""
    return simulaciones.obtener_resultados(db, sim_id)
