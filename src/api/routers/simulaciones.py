# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from api.schemas.simulacion import Message, SimulacionOut
from api.services import simulaciones, municipios
from api.deps import get_db
from api.core.security import get_current_user, require_role
import logging

from api.tasks.simulation_tasks import simular_red_interactiva

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["simulaciones"])

@router.post("/municipios/{municipio_id}/simulate", response_model=Message)
async def api_lanzar_simulacion(
    municipio_id: int,
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"]))
):
    """
    Launch async hydraulic simulation for a municipality.
    Returns immediately with task ID. Check /simulations for results.
    """
    # Simulacion pedida por un usuario: cola interactiva (no espera al beat);
    # la cola la decide task_routes
    task = simular_red_interactiva.apply_async(args=[municipio_id])
    
    return Message(
        message=f"Simulation launched for municipio {municipio_id}. Task ID: {task.id}. Check /simulations for results."
    )

@router.get("/municipios/{municipio_id}/simulations", response_model=List[SimulacionOut])
def api_listar_ultimas_simulaciones(
    municipio_id: int, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia", "operador"]))
):
    """Lista las últimas ejecuciones que terminaron para un municipio."""
    try:
        resultados = simulaciones.listar_ultimas(municipio_id)
        return resultados
    except Exception as e:
        logger.error(f"Error parseando simulación: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener simulaciones: {str(e)}"
        )

@router.get("/simulations/{sim_id}/resultados")
def api_obtener_resultados(
    sim_id: int, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "ingeniero", "gerencia"]))
):
    """Obtiene los resultados en formato bruto para graficación analítica manual desde el registro maestro (sim id)."""
    try:
        return simulaciones.obtener_resultados(sim_id)
    except Exception as e:
        logger.error(f"Error extrayendo resultados analiticos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener resultados: {str(e)}"
        )
