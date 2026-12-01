# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tareas de simulación horaria y manual de las redes.

Los nombres registrados en Celery (``tasks.simulation_tasks.*``) se conservan aunque
el módulo vive en ``api.tasks`` desde F10a: el *beat*, ``task_routes`` y los mensajes
que ya estén en Redis siguen usando esos nombres.
"""

import logging

from api.core.database import sesion_de_tarea
from api.services import municipios
from core.celery_app import celery_app
from epanet.simulator import SimulationError, simulate_municipio  # noqa: F401 (reexportado)

logger = logging.getLogger(__name__)


def _simular(tarea, municipio_id: int):
    """
    Simulación WNTR de una red (24 h) y recálculo de su confianza.

    simulate_municipio lanza SimulationError ante cualquier fallo real (antes
    devolvia {'success': False} y Celery marcaba SUCCESS sin reintentar).
    Aqui se reintenta y, agotados los reintentos, la tarea queda FAILURE.
    """
    logger.info(f"[Celery] Starting simulation for municipio_id={municipio_id}")

    try:
        with sesion_de_tarea() as db:
            muni = municipios.obtener_por_id(db, municipio_id)
            if not muni:
                raise ValueError(f"Municipio con id {municipio_id} no encontrado")
            result = simulate_municipio(municipio_codigo=muni["codigo"], duration_hours=24, test_mode=False, db=db)

        logger.info(f"[Celery] Simulation completed: {result}")

        # Semana 2: niveles de confianza y banda con los resultados nuevos
        # (la cola la decide task_routes: simulacion_batch)
        try:
            celery_app.send_task(
                "api.tasks.confianza_tasks.recalcular_confianza_task",
                args=[municipio_id],
            )
        except Exception as exc:  # no invalida una simulación ya guardada
            logger.warning(f"[Celery] No se pudo encolar el recálculo de confianza: {exc}", exc_info=True)
        return result

    except ValueError as exc:
        # Municipio inexistente: reintentar no lo arregla.
        logger.error(f"[Celery] Simulation failed (sin reintento): {exc}")
        raise
    except Exception as exc:
        logger.error(f"[Celery] Simulation failed: {exc}")
        raise tarea.retry(exc=exc) from exc


@celery_app.task(
    bind=True,
    name="tasks.simulation_tasks.simulate_municipio_task",
    max_retries=2,
    default_retry_delay=60,
)
def simulate_municipio_task(self, municipio_id: int):
    """Simulación periódica de una red (cola simulacion_batch, la del beat)."""
    return _simular(self, municipio_id)


@celery_app.task(
    bind=True,
    name="tasks.simulation_tasks.simular_red_interactiva",
    max_retries=2,
    default_retry_delay=60,
)
def simular_red_interactiva(self, red_id: int):
    """
    La misma simulación, pedida por un usuario (simulación manual o tras
    aprobar una calibración). Va a simulacion_interactiva para no esperar
    detrás del beat horario.
    """
    return _simular(self, red_id)


@celery_app.task(bind=True, name="tasks.simulation_tasks.simulate_all_municipios_task", max_retries=1)
def simulate_all_municipios_task(self):
    """
    Simulate ALL active municipalities.
    Called by Celery Beat every hour.
    """
    logger.info("[Celery] Starting scheduled simulation for all municipalities")

    with sesion_de_tarea() as db:
        municipios_list = municipios.listar_activos(db)

    results = []
    for municipio in municipios_list:
        municipio_id = municipio.get("id")
        if municipio_id:
            result = simulate_municipio_task.apply_async(args=[municipio_id])
            results.append({"municipio_id": municipio_id, "task_id": result.id})

    logger.info(f"[Celery] Launched {len(results)} simulation tasks")
    return results
