from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from psycopg2.extensions import cursor
from schemas.simulacion import Message, SimulacionOut
from db_helpers import simulaciones, municipios
from api.deps import get_db
import logging

from epanet.simulator import simulate_municipio

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["simulaciones"])

@router.post("/municipios/{municipio_id}/simulate", response_model=Message)
def api_simulate_network(municipio_id: int, db: cursor = Depends(get_db)):
    """
    Punto de entrada de API para iniciar la simulación en demanda.
    """
    muni = municipios.obtener_por_id(municipio_id)
    if not muni:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Municipio no encontrado"
        )
        
    try:
        # Phase 1: Call simulator synchronously. 
        simulate_municipio(muni["codigo"])
        
        # PHASE 2: Replace the above synchronous call with:
        # from tasks.simulation_tasks import simulate_network_task
        # simulate_network_task.delay(municipio_id)
        
        return Message(message="Simulación completada (modo Síncrono Fase 1)")
    except Exception as e:
        logger.error(f"Error en simulate: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error durante simulación: {str(e)}"
        )

@router.get("/municipios/{municipio_id}/simulations", response_model=List[SimulacionOut])
def api_listar_ultimas_simulaciones(municipio_id: int, db: cursor = Depends(get_db)):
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
def api_obtener_resultados(sim_id: int, db: cursor = Depends(get_db)):
    """Obtiene los resultados en formato bruto para graficación analítica manual desde el registro maestro (sim id)."""
    try:
        return simulaciones.obtener_resultados(sim_id)
    except Exception as e:
        logger.error(f"Error extrayendo resultados analiticos: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener resultados: {str(e)}"
        )
