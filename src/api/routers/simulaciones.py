# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.simulacion import Message, SimulacionOut
from api.services import simulaciones
from api.tasks.simulation_tasks import simular_red_interactiva

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["simulaciones"])


@router.post("/redes/{red_id}/simulate", response_model=Message)
def api_lanzar_simulacion(
    red_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """
    Launch async hydraulic simulation for a municipality.
    Returns immediately with task ID. Check /simulations for results.
    """
    # F13: solo redes visibles para el usuario (la tarea también corre en su organización)
    if not db.execute(text("SELECT 1 FROM redes WHERE id = :r"), {"r": red_id}).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Red no encontrada")
    db.rollback()
    # Simulacion pedida por un usuario: cola interactiva (no espera al beat);
    # la cola la decide task_routes
    task = simular_red_interactiva.apply_async(args=[red_id])

    return Message(message=f"Simulation launched for red {red_id}. Task ID: {task.id}. Check /simulations for results.")


@router.get("/redes/{red_id}/simulations", response_model=list[SimulacionOut])
def api_listar_ultimas_simulaciones(
    red_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"])),
):
    """Lista las últimas ejecuciones que terminaron para una red."""
    try:
        resultados = simulaciones.listar_ultimas(db, red_id)
        return resultados
    except Exception as e:
        logger.error(f"Error parseando simulación: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error al obtener simulaciones: {str(e)}"
        ) from e


@router.get("/simulations/{sim_id}/resultados")
def api_obtener_resultados(
    sim_id: int,
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"])),
):
    """Obtiene los resultados en formato bruto para graficación analítica manual desde el registro maestro (sim id)."""
    try:
        return simulaciones.obtener_resultados(db, sim_id)
    except Exception as e:
        logger.error(f"Error extrayendo resultados analiticos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error al obtener resultados: {str(e)}"
        ) from e
