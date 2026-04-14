import logging
from core.celery_app import celery_app
from db_helpers import municipios
from epanet.simulator import simulate_municipio

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, name="simulate_network")
def simulate_network_task(self, municipio_id: int):
    """
    Tarea pesada que enviará al entorno asíncrono para su posterior procesamiento.
    Se pre-crea en la Fase 1 para tener la estructura limpia para la Fase 2.
    """
    logger.info(f"Iniciando simulación asíncrona para municipio_id: {municipio_id}")
    
    try:
        muni = municipios.obtener_por_id(municipio_id)
        if not muni:
            raise ValueError(f"Municipio con id {municipio_id} no encontrado")
            
        # Ejecuta la lógica existente
        result = simulate_municipio(muni["codigo"])
        if not result.get("success"):
            raise Exception(result.get("error", "Error desconocido en simulación"))
            
        logger.info(f"Simulacion de municipio_id {municipio_id} con éxito.")
        return {"status": "success", "municipio_id": municipio_id}
        
    except Exception as exc:
        logger.error(f"Falla de simulador: {str(exc)}")
        # Propagar error o retrys... Phase 2 logic here.
        raise self.retry(exc=exc, countdown=60, max_retries=3)
