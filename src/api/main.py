import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routers import municipios, nodos, simulaciones
from api.routers.red import router as red_router
from api.routers.alertas import router as alertas_router
from api.routers.auth import router as auth_router
from api.routers.calibration import router as calibration_router  # Fase 3A
from api.routers.scenarios import router as scenarios_router  # Fase 4A
from api.routers import kpis
from api.routers.balance import router as balance_router  # Fase 6A
from api.routers.calidad import router as calidad_router  # Fase 6B
from api.routers.reportes import router as reportes_router  # Fase 6C
from api.routers import telemetria  # Fase 7A
from api.routers import tareas
# TODO (Pre-Fase 7): Desactivado para evitar duplicidad con Celery Beat
# from src.orchestrator.scheduler import SimulationScheduler

from api.core.logging import setup_logging
from sqlalchemy import text
from api.core.database import SessionLocal
import redis
import os

# Configurar logs JSON
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan de la app. SimulationScheduler desactivado: Celery Beat maneja la simulación horaria."""
    # TODO (Pre-Fase 7): Celery Beat gestiona 'simulate-every-hour' via beat_schedule en celery_app.py
    # scheduler.start()  # Desactivado — race condition con Celery Beat en escritura de BD
    logger.info("BlueMetrics API iniciada. Schedulers gestionados por Celery Beat.")
    yield
    # scheduler.stop()  # Desactivado
    logger.info("BlueMetrics API detenida.")


app = FastAPI(
    title="BlueMetrics API",
    version="9.0.0",
    description="Gemelo Digital Hidráulico",
    lifespan=lifespan
)

# Configuración CORS estricta
cors_origins_str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8000,http://localhost:5173")
CORS_ORIGINS = [origin.strip() for origin in cors_origins_str.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,  # ✅ Solo orígenes explícitos
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)

# Inclusión de enrutadores
app.include_router(municipios.router)
app.include_router(nodos.router)
app.include_router(simulaciones.router)
app.include_router(kpis.router)
app.include_router(red_router, prefix="/api/v1")
app.include_router(alertas_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(calibration_router, prefix="/api/v1")  # Fase 3A
app.include_router(scenarios_router, prefix="/api/v1")  # Fase 4A
app.include_router(balance_router)  # Fase 6A (prefix ya definido en router)
app.include_router(calidad_router)  # Fase 6B (prefix ya definido en router)
app.include_router(reportes_router)  # Fase 6C (prefix ya definido en router)
app.include_router(telemetria.router)  # Fase 7A (prefix ya definido en router)
app.include_router(tareas.router, prefix="/api/v1/tareas", tags=["Tareas Async"])

@app.get("/health", tags=["system"])
def health_check():
    """Endpoint de comprobación de salud dinámica del sistema."""
    health_status = {
        "status": "healthy",
        "version": "9.0.0",
        "dependencies": {
            "postgres": "down",
            "redis": "down"
        }
    }
    
    # Check Postgres
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            health_status["dependencies"]["postgres"] = "up"
    except Exception as e:
        logger.error(f"Postgres healthcheck failed: {str(e)}")
        
    # Check Redis
    try:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        r = redis.from_url(redis_url)
        if r.ping():
            health_status["dependencies"]["redis"] = "up"
    except Exception as e:
        logger.error(f"Redis healthcheck failed: {str(e)}")

    if "down" in health_status["dependencies"].values():
        health_status["status"] = "degraded"
        # FastAPI Response modification
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content=health_status)

    return health_status
