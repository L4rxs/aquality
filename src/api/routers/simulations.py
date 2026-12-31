# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.simulation import SimulationLaunched, SimulationOut
from api.schemas.tool_endpoint_contracts import SimulationResultRowOut
from api.services import simulations

router = APIRouter(prefix="/api/v1", tags=["simulaciones"])


@router.post("/networks/{network_id}/simulate", response_model=SimulationLaunched, summary="Api Lanzar Simulacion")
def api_launch_simulation(
    network_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: RBAC protection
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """
    Lanza la simulación hidráulica de la red y responde de inmediato con el id de la tarea.

    El avance se consulta en `GET /tasks/{task_id}` y el resultado en `/networks/{network_id}/simulations`.
    """
    task_id = simulations.enqueue_interactive(db, network_id)
    return SimulationLaunched(message=f"Simulación de la red {network_id} en curso. Tarea: {task_id}.", task_id=task_id)


@router.get(
    "/networks/{network_id}/simulations", response_model=list[SimulationOut], summary="Api Listar Ultimas Simulaciones"
)
def api_list_latest_simulations(
    network_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: RBAC protection
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"])),
):
    """Lista las últimas ejecuciones que terminaron para una red."""
    # An unexpected failure is logged and answered by `problems.handle_unhandled`, with no internal details
    return simulations.list_latest(db, network_id)


@router.get(
    "/simulations/{sim_id}/results",
    response_model=list[SimulationResultRowOut],
    summary="Api Obtener Resultados",
)
def api_get_results(
    sim_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: RBAC protection
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """Obtiene los resultados en formato bruto para graficación analítica manual desde el registro maestro (sim id)."""
    return simulations.get_results(db, sim_id)
