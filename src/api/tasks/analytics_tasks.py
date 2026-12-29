# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Tasks of the demand forecast (E1a) and the detection of possible leaks (E1b). Queue `simulation_batch`, off by
default (``ANALYTICS_ENABLED``).

`schedule_forecasts` and `schedule_detections` are the only ones that go through every organization, and they only
enqueue: each `forecast_network` or `detect_network` runs in the context of the organization that owns the network
and refuses any other.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from typing import Any

from celery import shared_task
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls
from api.core.database import task_session
from api.core.errors import DomainError
from api.services.analytics import detection, forecast
from core.config import settings

logger = logging.getLogger(__name__)


def _schedule(label: str, disabled_message: str, request: Callable[[Session, int], str]) -> dict[str, Any]:
    """Enqueues a task for each active network, inside the context of its organization."""
    if not settings.analytics_enabled:
        return {"message": disabled_message, "networks": []}
    with task_session() as db:
        networks = db.execute(
            text("SELECT id, organization_id FROM networks WHERE is_active ORDER BY organization_id, id")
        ).all()
    results: list[dict[str, Any]] = []
    for network in networks:
        with rls.context(rls.for_organization(network.organization_id)), task_session() as db:
            try:
                results.append({"network_id": network.id, "task_id": request(db, network.id)})
            except DomainError as exc:  # without enough telemetry, or already running
                results.append({"network_id": network.id, "message": exc.detail})
    enqueued = sum("task_id" in r for r in results)
    logger.info("[%s] redes=%d encoladas=%d", label, len(results), enqueued)
    return {"message": None, "networks": results}


@shared_task(name="api.tasks.analytics_tasks.schedule_forecasts")
def schedule_forecasts() -> dict[str, Any]:
    """Enqueues the forecast of each active network."""
    return _schedule("PRONOSTICO", forecast.DISABLED_MESSAGE, forecast.request_run)


@shared_task(name="api.tasks.analytics_tasks.schedule_detections")
def schedule_detections() -> dict[str, Any]:
    """Enqueues the detection of possible leaks of each active network."""
    return _schedule("DETECCION", detection.DISABLED_MESSAGE, detection.request_run)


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


@shared_task(name="api.tasks.analytics_tasks.detect_network")
def detect_network(network_id: int) -> dict[str, Any]:
    """Looks for possible leaks in the sensors of a network, only in the context of its organization."""
    if rls.current_organization() is None:
        raise PermissionError("La detección de una red solo corre en el contexto de su organización")
    if not settings.analytics_enabled:
        return {"network_id": network_id, "message": detection.DISABLED_MESSAGE, "evaluated": 0, "new_alerts": 0}
    try:
        with task_session() as db:
            return detection.run_network(db, network_id)
    except DomainError as exc:  # Celery cannot store it as the result of the task
        raise ValueError(f"{exc.detail} ({network_id})") from exc
