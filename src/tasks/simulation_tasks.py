from core.celery_app import celery_app, QUEUE_SIM_BATCH
import logging
from epanet.simulator import simulate_municipio, SimulationError
from db_helpers import municipios

logger = logging.getLogger(__name__)

@celery_app.task(
    bind=True,
    name='tasks.simulation_tasks.simulate_municipio_task',
    max_retries=2,
    default_retry_delay=60,
    soft_time_limit=240,
    time_limit=300
)
def simulate_municipio_task(self, municipio_id: int):
    """
    Execute WNTR simulation for a specific municipality.
    This task replaces manual `python src/main.py --simulate`.

    simulate_municipio lanza SimulationError ante cualquier fallo real (antes
    devolvia {'success': False} y Celery marcaba SUCCESS sin reintentar).
    Aqui se reintenta y, agotados los reintentos, la tarea queda FAILURE.
    """
    logger.info(f"[Celery] Starting simulation for municipio_id={municipio_id}")
    
    try:
        muni = municipios.obtener_por_id(municipio_id)
        if not muni:
            raise ValueError(f"Municipio con id {municipio_id} no encontrado")
            
        # Call existing simulator logic (reuse what already works!)
        result = simulate_municipio(
            municipio_codigo=muni["codigo"],
            duration_hours=24,
            test_mode=False
        )
        
        logger.info(f"[Celery] Simulation completed: {result}")

        # Semana 2: niveles de confianza y banda con los resultados nuevos
        try:
            celery_app.send_task(
                "api.tasks.confianza_tasks.recalcular_confianza_task",
                args=[municipio_id],
                queue=QUEUE_SIM_BATCH,
            )
        except Exception as exc:  # no invalida una simulación ya guardada
            logger.warning(f"[Celery] No se pudo encolar el recálculo de confianza: {exc}")
        return result
        
    except ValueError as exc:
        # Municipio inexistente: reintentar no lo arregla.
        logger.error(f"[Celery] Simulation failed (sin reintento): {exc}")
        raise
    except Exception as exc:
        logger.error(f"[Celery] Simulation failed: {exc}")
        raise self.retry(exc=exc)

@celery_app.task(
    bind=True,
    name='tasks.simulation_tasks.simulate_all_municipios_task',
    max_retries=1
)
def simulate_all_municipios_task(self):
    """
    Simulate ALL active municipalities.
    Called by Celery Beat every hour.
    """
    from db_helpers.municipios import listar_activos
    
    logger.info("[Celery] Starting scheduled simulation for all municipalities")
    
    municipios_list = listar_activos()
    
    results = []
    for municipio in municipios_list:
        municipio_id = municipio.get('id')
        if municipio_id:
            result = simulate_municipio_task.apply_async(
                args=[municipio_id], queue=QUEUE_SIM_BATCH
            )
            results.append({'municipio_id': municipio_id, 'task_id': result.id})
    
    logger.info(f"[Celery] Launched {len(results)} simulation tasks")
    return results
