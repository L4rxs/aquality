import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from api.core.health import get_health_status
from api.core.rate_limit import health_limiter
from api.routers import municipios, simulaciones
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
from api.routers.scada_control import router as scada_control_router  # Fase 10.4
from api.routers.redes import router as redes_router
from api.routers.campo import router as campo_router  # Semana 2
from api.routers.auditoria import router as auditoria_router  # Semana 3
from api.routers.ia import router as ia_router  # F5: estado de la IA por red
# TODO (Pre-Fase 7): Desactivado para evitar duplicidad con Celery Beat
# from src.orchestrator.scheduler import SimulationScheduler

from api.core.logging import setup_logging, log_requests
from sqlalchemy import text
from api.core.database import SessionLocal
import redis
import os
import structlog

# Configurar logs JSON
setup_logging()
logger = structlog.get_logger(__name__)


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
    version="9.5.0",
    description="Gemelo Digital Hidráulico",
    lifespan=lifespan
)

# Integrar middleware de logging estructurado
app.middleware("http")(log_requests)

# Configuración CORS estricta
cors_origins_str = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8000,http://localhost:5173,http://localhost:3002,http://127.0.0.1:3002,http://localhost:3003,http://127.0.0.1:3003")
CORS_ORIGINS = [origin.strip() for origin in cors_origins_str.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,  # ✅ Solo orígenes explícitos
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
    # Huellas de integridad de los PDF (dictamen de auditoría y reportes)
    # Retry-After: espera del bloqueo de login (429, F2)
    expose_headers=["X-Content-SHA256", "X-Huella-SHA256", "Content-Disposition", "Retry-After"],
)

# Inclusión de enrutadores
app.include_router(municipios.router)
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
from api.routers.overview import router as overview_router

app.include_router(overview_router)
app.include_router(scada_control_router, prefix="/api/v1")  # Fase 10.4 Sprint 4
app.include_router(redes_router, prefix="/api/v1")
app.include_router(campo_router, prefix="/api/v1")  # Semana 2: mediciones de campo
app.include_router(auditoria_router, prefix="/api/v1")  # Semana 3: auditoría de proyectos
app.include_router(ia_router, prefix="/api/v1")  # F5

@app.get("/health", tags=["system"])
def health_check(request: Request):
    """Health check enriquecido con rate limiting."""
    health_limiter.check(request)
    
    health = get_health_status(version=app.version)
    
    if health["status"] == "healthy":
        status_code = 200
    elif health["status"] == "degraded":
        status_code = 200  # Sigue respondiendo pero degradado
    else:
        status_code = 503  # Service Unavailable
    
    return JSONResponse(content=health, status_code=status_code)
