# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Demand forecast tasks (E1a). Queue `simulation_batch`, off by default (``ANALYTICS_ENABLED``).

`schedule_forecasts` is the only one that goes through every organization, and it only enqueues: each
`forecast_network` runs in the context of the organization that owns the network and refuses any other.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from celery import shared_task
from sqlalchemy import text

from api.core import rls
from api.core.database import task_session
from api.core.errors import DomainError
from api.services.analytics import forecast
from core.config import settings

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.analytics_tasks.schedule_forecasts")
def schedule_forecasts() -> dict[str, Any]:
    """Enqueues the forecast of each active network, inside the context of its organization."""
    if not settings.analytics_enabled:
        return {"message": forecast.DISABLED_MESSAGE, "networks": []}
    with task_session() as db:
        networks = db.execute(
            text("SELECT id, organization_id FROM networks WHERE is_active ORDER BY organization_id, id")
        ).all()
    results: list[dict[str, Any]] = []
    for network in networks:
        with rls.context(rls.for_organization(network.organization_id)), task_session() as db:
            try:
                results.append({"network_id": network.id, "task_id": forecast.request_run(db, network.id)})
            except DomainError as exc:  # without enough telemetry, or already running
                results.append({"network_id": network.id, "message": exc.detail})
    enqueued = sum("task_id" in r for r in results)
    logger.info("[PRONOSTICO] redes=%d encoladas=%d", len(results), enqueued)
    return {"message": None, "networks": results}


@shared_task(bind=True, name="api.tasks.analytics_tasks.forecast_network")
def forecast_network(self, network_id: int) -> dict[str, Any]:
    """Forecasts the flow sensors of a network, only in the context of its organization."""
    if rls.current_organization() is None:
        raise PermissionError("El pronóstico de una red solo corre en el contexto de su organización")
    if not settings.analytics_enabled:
        return {"network_id": network_id, "message": forecast.DISABLED_MESSAGE, "forecast_sensors": 0}
    try:
        with task_session() as db:
            return forecast.run_network(db, network_id, self.request.id or str(uuid.uuid4()))
    except DomainError as exc:  # Celery cannot store it as the result of the task
        raise ValueError(f"{exc.detail} ({network_id})") from exc
