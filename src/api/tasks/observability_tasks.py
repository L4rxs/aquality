# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tareas Celery de observabilidad y alertas."""
from celery import shared_task
from datetime import datetime, timezone
import structlog

from api.core.health import get_health_status
from api.core.alerts import alert_sender, AlertSeverity

logger = structlog.get_logger("api.tasks.observability")


@shared_task(name="observability.check_system_health")
def check_system_health():
    """
    Verifica la salud del sistema y envía alertas si hay problemas.
    Programada cada 5 minutos vía Celery Beat.
    """
    health = get_health_status()
    
    # Alertas por componentes caídos
    for component, data in health.get("dependencies", {}).items():
        if data.get("status") == "unhealthy":
            alert_sender.send_alert(
                severity=AlertSeverity.CRITICAL,
                title=f"{component.capitalize()} está caído",
                message=f"El componente {component} reporta estado unhealthy.",
                context={
                    "component": component,
                    "error": data.get("error", "unknown"),
                    "system_status": health.get("status")
                },
                action_suggested=f"Reiniciar contenedor: docker compose restart {component}"
            )
            
    # Alertas por datos no frescos
    freshness = health.get("data_freshness", {})
    sim_data = freshness.get("ultima_simulacion", {})
    
    if sim_data.get("status") == "stale":
        age = sim_data.get("age_minutes", 0)
        if age > 180:  # Más de 3 horas sin simulación
            alert_sender.send_alert(
                severity=AlertSeverity.CRITICAL,
                title="Simulaciones detenidas",
                message=f"No hay simulaciones nuevas en {age:.0f} minutos.",
                context={
                    "age_minutes": age,
                    "last_timestamp": sim_data.get("timestamp")
                },
                action_suggested="Verificar worker celery-sim: docker compose logs celery-sim"
            )
        elif age > 90:  # Más de 1.5 horas
            alert_sender.send_alert(
                severity=AlertSeverity.WARNING,
                title="Simulaciones con retraso",
                message=f"Última simulación hace {age:.0f} minutos.",
                context={
                    "age_minutes": age,
                    "last_timestamp": sim_data.get("timestamp")
                },
                action_suggested="Monitorear. Si persiste > 3h, verificar celery-sim."
            )
            
    logger.info(
        "system_health_checked",
        overall_status=health.get("status"),
        sim_status=sim_data.get("status", "unknown")
    )
    
    return {
        "status": health.get("status"),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
