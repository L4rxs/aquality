# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Hourly and manual simulation tasks of the networks.

The names registered in Celery start with ``tasks.simulation_tasks.``, although the module has lived
in ``api.tasks`` since F10a.
"""

import logging

from api.core.database import task_session
from api.services import networks
from core.celery_app import celery_app
from epanet.simulator import SimulationError, simulate_network  # noqa: F401 (reexportado)

logger = logging.getLogger(__name__)


def _simulate(task, network_id: int):
    """
    WNTR simulation of a network (24 h) and recalculation of its confidence.

    simulate_network raises SimulationError on any real failure (it used to return
    {'success': False} and Celery marked SUCCESS without retrying). Here it is retried and, once the
    retries run out, the task ends as FAILURE.
    """
    logger.info(f"[Celery] Starting simulation for red_id={network_id}")

    try:
        with task_session() as db:
            network = networks.get_by_id(db, network_id)
            if not network:
                raise ValueError(f"Red con id {network_id} no encontrado")
            result = simulate_network(network_code=network["codigo"], duration_hours=24, test_mode=False, db=db)

        logger.info(f"[Celery] Simulation completed: {result}")

        # Week 2: confidence levels and band with the new results (task_routes decides the queue: simulation_batch)
        try:
            celery_app.send_task(
                "api.tasks.confidence_tasks.recompute_confidence_task",
                args=[network_id],
            )
        except Exception as exc:  # it does not invalidate a simulation already stored
            logger.warning(f"[Celery] No se pudo encolar el recálculo de confianza: {exc}", exc_info=True)
        return result

    except ValueError as exc:
        # Non-existent network: retrying does not fix it.
        logger.error(f"[Celery] Simulation failed (sin reintento): {exc}")
        raise
    except Exception as exc:
        logger.error(f"[Celery] Simulation failed: {exc}")
        raise task.retry(exc=exc) from exc


@celery_app.task(
    bind=True,
    name="tasks.simulation_tasks.simulate_network_task",
    max_retries=2,
    default_retry_delay=60,
)
def simulate_network_task(self, network_id: int):
    """Periodic simulation of a network (queue simulation_batch, the beat's one)."""
    return _simulate(self, network_id)


@celery_app.task(
    bind=True,
    name="tasks.simulation_tasks.simulate_network_interactive",
    max_retries=2,
    default_retry_delay=60,
)
def simulate_network_interactive(self, network_id: int):
    """
    The same simulation, requested by a user (manual simulation or after
    approving a calibration). It goes to simulation_interactive so it does not wait
    behind the hourly beat.
    """
    return _simulate(self, network_id)


@celery_app.task(bind=True, name="tasks.simulation_tasks.simulate_all_networks_task", max_retries=1)
def simulate_all_networks_task(self):
    """
    Simulate ALL active municipalities.
    Called by Celery Beat every hour.
    """
    logger.info("[Celery] Starting scheduled simulation for all municipalities")

    with task_session() as db:
        network_list = networks.list_active(db)

    results = []
    for network in network_list:
        network_id = network.get("id")
        if network_id:
            result = simulate_network_task.apply_async(args=[network_id])
            results.append({"red_id": network_id, "task_id": result.id})

    logger.info(f"[Celery] Launched {len(results)} simulation tasks")
    return results
