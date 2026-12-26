# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Celery tasks for observability and alerts."""

from datetime import UTC, datetime

import structlog
from celery import shared_task

from api.core.alerts import AlertSeverity, alert_sender
from api.core.health import get_health_status

logger = structlog.get_logger("api.tasks.observability")


@shared_task(name="observability.check_system_health")
def check_system_health():
    """
    Checks the system's health and sends alerts if there are problems.
    Scheduled every 5 minutes through Celery Beat.
    """
    health = get_health_status()

    # Alerts for components that are down
    for component, data in health.get("dependencies", {}).items():
        if data.get("status") == "unhealthy":
            alert_sender.send_alert(
                severity=AlertSeverity.CRITICAL,
                title=f"{component.capitalize()} está caído",
                message=f"El componente {component} reporta estado unhealthy.",
                context={
                    "component": component,
                    "error": data.get("error", "unknown"),
                    "system_status": health.get("status"),
                },
                action_suggested=f"Reiniciar contenedor: docker compose restart {component}",
            )

    # Alerts for data that is not fresh
    freshness = health.get("data_freshness", {})
    sim_data = freshness.get("ultima_simulacion", {})

    if sim_data.get("status") == "stale":
        age = sim_data.get("age_minutes", 0)
        if age > 180:  # More than 3 hours without a simulation
            alert_sender.send_alert(
                severity=AlertSeverity.CRITICAL,
                title="Simulaciones detenidas",
                message=f"No hay simulaciones nuevas en {age:.0f} minutos.",
                context={"age_minutes": age, "last_timestamp": sim_data.get("timestamp")},
                action_suggested="Verificar worker celery-sim: docker compose logs celery-sim",
            )
        elif age > 90:  # More than 1.5 hours
            alert_sender.send_alert(
                severity=AlertSeverity.WARNING,
                title="Simulaciones con retraso",
                message=f"Última simulación hace {age:.0f} minutos.",
                context={"age_minutes": age, "last_timestamp": sim_data.get("timestamp")},
                action_suggested="Monitorear. Si persiste > 3h, verificar celery-sim.",
            )

    logger.info(
        "system_health_checked", overall_status=health.get("status"), sim_status=sim_data.get("status", "unknown")
    )

    return {"status": health.get("status"), "timestamp": datetime.now(UTC).isoformat()}
