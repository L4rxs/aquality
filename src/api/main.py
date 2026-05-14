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
# TODO (Pre-Fase 7): Desactivado para evitar duplicidad con Celery Beat
# from src.orchestrator.scheduler import SimulationScheduler

logger = logging.getLogger(__name__)

# TODO (Pre-Fase 7): Desactivado para evitar duplicidad con Celery Beat
# scheduler = SimulationScheduler()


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
    version="0.1.0",
    description="Gemelo Digital Hidráulico",
    lifespan=lifespan
)

# Configuración CORS permisiva para desarrollo local
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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

@app.get("/health", tags=["system"])
def health_check():
    """Endpoint de comprobación de salud del sistema."""
    return {
        "status": "healthy",
        "version": "0.1.0",
        "scheduler_running": False,  # Gestionado por Celery Beat (Pre-Fase 7)
    }
