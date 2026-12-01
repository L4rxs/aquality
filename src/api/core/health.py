# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Health check enriquecido con métricas de frescura."""

import logging
import os
from datetime import UTC, datetime

import redis
from sqlalchemy import text

from api.core.database import sesion_de_tarea

logger = logging.getLogger(__name__)


def check_postgres() -> dict:
    """Verifica conexión a PostgreSQL y métricas básicas."""
    try:
        with sesion_de_tarea() as db:
            # Ping básico
            db.execute(text("SELECT 1"))

            # Conteos rápidos
            municipios = db.execute(text("SELECT COUNT(*) FROM municipios WHERE activo = TRUE")).scalar()

            nodos = db.execute(text("SELECT COUNT(*) FROM nodos WHERE activo = TRUE")).scalar()

            return {"status": "healthy", "municipios_activos": municipios, "nodos_activos": nodos}
    except Exception as e:
        logger.warning("Salud: la base de datos no responde", exc_info=True)
        return {"status": "unhealthy", "error": str(e)}


def check_redis() -> dict:
    """Verifica conexión a Redis."""
    try:
        redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
        r = redis.from_url(redis_url, socket_timeout=2)
        r.ping()
        info = r.info("memory")
        return {"status": "healthy", "used_memory_mb": round(info.get("used_memory", 0) / 1024 / 1024, 2)}
    except Exception as e:
        logger.warning("Salud: Redis no responde", exc_info=True)
        return {"status": "unhealthy", "error": str(e)}


def check_celery_workers() -> dict:
    """Verifica estado de workers Celery con caché en Redis para evitar saturación de pidbox."""
    import json

    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
    try:
        r = redis.from_url(redis_url, socket_timeout=2)
        cached = r.get("health:celery_status")
        if cached:
            return json.loads(cached.decode())
    except Exception:
        logger.warning("Salud: caché de Celery en Redis no disponible", exc_info=True)
        r = None

    try:
        from core.celery_app import celery_app

        inspect = celery_app.control.inspect(timeout=2.0)
        ping = inspect.ping() or {}

        workers = []
        for worker_name in ping.keys():
            workers.append(
                {
                    "name": worker_name,
                    "active_tasks": 0,  # Simplificado para evitar doble timeout y sobrecarga
                }
            )

        result = {"status": "healthy" if workers else "unhealthy", "workers": workers, "count": len(workers)}

        # Guardar en caché por 10 segundos
        if r is not None:
            try:
                r.setex("health:celery_status", 10, json.dumps(result))
            except redis.RedisError:
                # La caché es opcional: sin Redis se consulta a Celery cada vez
                logger.debug("No se pudo guardar el estado de Celery en la caché", exc_info=True)

        return result
    except Exception as e:
        logger.warning("Salud: no se pudo consultar a los workers de Celery", exc_info=True)
        return {"status": "unhealthy", "error": str(e)}


def check_data_freshness() -> dict:
    """Verifica frescura de datos críticos."""
    try:
        with sesion_de_tarea() as db:
            now = datetime.now(UTC)

            # Última simulación
            last_sim = db.execute(
                text("""
                SELECT MAX(timestamp) FROM resultados_simulacion
            """)
            ).scalar()

            # Última alerta generada
            last_alert = db.execute(
                text("""
                SELECT MAX(created_at) FROM alertas
            """)
            ).scalar()

            freshness = {}

            if last_sim:
                # Asegurar timezone naive convertida a UTC
                last_sim_utc = last_sim.replace(tzinfo=UTC) if last_sim.tzinfo is None else last_sim.astimezone(UTC)
                age_minutes = (now - last_sim_utc).total_seconds() / 60
                freshness["ultima_simulacion"] = {
                    "timestamp": last_sim.isoformat(),
                    "age_minutes": round(age_minutes, 1),
                    # La simulación horaria guarda hasta la última hora COMPLETA,
                    # así que la antigüedad normal oscila entre 60 y 120 min. Con
                    # 90 min el estado alternaba healthy/degraded cada hora.
                    # 150 min = un beat perdido + margen.
                    "status": "fresh" if age_minutes < 150 else "stale",
                }

            if last_alert:
                last_alert_utc = (
                    last_alert.replace(tzinfo=UTC) if last_alert.tzinfo is None else last_alert.astimezone(UTC)
                )
                age_hours = (now - last_alert_utc).total_seconds() / 3600
                freshness["ultima_alerta"] = {"timestamp": last_alert.isoformat(), "age_hours": round(age_hours, 1)}

            return freshness
    except Exception as e:
        logger.warning("Salud: no se pudo calcular la frescura de los datos", exc_info=True)
        return {"error": str(e)}


def get_health_status(version: str = "9.5.0") -> dict:
    """Obtiene estado completo de salud del sistema."""
    postgres = check_postgres()
    redis_status = check_redis()
    celery = check_celery_workers()
    freshness = check_data_freshness()

    # Determinar salud global
    all_healthy = (
        postgres["status"] == "healthy" and redis_status["status"] == "healthy" and celery["status"] == "healthy"
    )

    # Determinar frescura global
    sim_status = freshness.get("ultima_simulacion", {}).get("status", "unknown")
    data_fresh = sim_status == "fresh"

    return {
        "status": "healthy" if all_healthy and data_fresh else "degraded" if all_healthy else "unhealthy",
        "version": version,
        "timestamp": datetime.now(UTC).isoformat(),
        "dependencies": {"postgres": postgres, "redis": redis_status, "celery": celery},
        "data_freshness": freshness,
    }
