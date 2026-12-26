# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.simulation import SimulationLaunched, SimulationOut
from api.services import simulations

router = APIRouter(prefix="/api/v1", tags=["simulaciones"])


@router.post("/redes/{red_id}/simulate", response_model=SimulationLaunched)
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
    task_id = simulations.enqueue_interactive(db, red_id)
    return SimulationLaunched(message=f"Simulación de la red {red_id} en curso. Tarea: {task_id}.", task_id=task_id)


@router.get("/redes/{red_id}/simulations", response_model=list[SimulationOut])
def api_listar_ultimas_simulaciones(
    red_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"])),
):
    """Lista las últimas ejecuciones que terminaron para una red."""
    # Un fallo inesperado lo registra y responde `problemas.manejar_no_controlada`, sin detalles internos
    return simulations.list_latest(db, red_id)


@router.get("/simulations/{sim_id}/resultados")
def api_obtener_resultados(
    sim_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """Obtiene los resultados en formato bruto para graficación analítica manual desde el registro maestro (sim id)."""
    return simulations.get_results(db, sim_id)
