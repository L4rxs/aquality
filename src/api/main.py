# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import os
from contextlib import asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import JSONResponse

from api.core import rls
from api.core.compat import DeprecatedAliases
from api.core.health import get_health_status
from api.core.logging import log_requests, setup_logging
from api.core.problems import register as registrar_problemas
from api.core.rate_limit import health_limiter
from api.core.security import require_role
from api.routers import (
    kpis,
    simulaciones,
    tareas,
    telemetria,  # Fase 7A
)
from api.routers.alertas import router as alertas_router
from api.routers.auditoria import router as auditoria_router  # Semana 3
from api.routers.auth import router as auth_router
from api.routers.balance import router as balance_router  # Fase 6A
from api.routers.calibration import router as calibration_router  # Fase 3A
from api.routers.calidad import router as calidad_router  # Fase 6B
from api.routers.campo import router as campo_router  # Semana 2
from api.routers.contingency import router as contingency_router
from api.routers.firmas import router as firmas_router  # F27
from api.routers.flow_zones import router as flow_zones_router
from api.routers.ia import router as ia_router  # F5: estado de la IA por red
from api.routers.modules import router as modules_router
from api.routers.overview import router as overview_router
from api.routers.perfil_profesional import router as perfil_profesional_router  # F27
from api.routers.red import router as red_router
from api.routers.redes import router as redes_router
from api.routers.reportes import router as reportes_router  # Fase 6C
from api.routers.scada_control import router as scada_control_router  # Fase 10.4
from api.routers.scenarios import router as scenarios_router  # Fase 4A
from api.routers.usuarios import router as usuarios_router  # F27b
from api.routers.visitas import router as visitas_router  # F12: planes de visita de campo

# Configurar logs JSON
setup_logging()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida de la app. La simulación horaria la programa Celery Beat."""
    logger.info("Aquality API iniciada. Schedulers gestionados por Celery Beat.")
    yield
    # scheduler.stop()  # Desactivado
    logger.info("Aquality API detenida.")


# F6: la documentación interactiva ya no es pública. FastAPI no publica
# /docs, /redoc ni /openapi.json; se sirven abajo como rutas que exigen el rol
# `admin` (cookie de sesión o Bearer), así el test transversal de F2 las cubre.
# El paso 4 de la demostración ya no la usa (pantalla /calibracion).
app = FastAPI(
    title="Aquality API",
    version="9.5.0",
    description="Gemelo Digital Hidráulico",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Integrar middleware de logging estructurado
app.middleware("http")(log_requests)

# Configuración CORS estricta
cors_origins_str = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:8000,http://localhost:5173,http://localhost:3002,http://127.0.0.1:3002,http://localhost:3003,http://127.0.0.1:3003",
)
CORS_ORIGINS = [origin.strip() for origin in cors_origins_str.split(",") if origin.strip()]

# F10a: errores en formato único RFC 9457 (application/problem+json)
registrar_problemas(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,  # ✅ Solo orígenes explícitos
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
    # Huellas de integridad de los PDF (dictamen de auditoría y reportes)
    # Retry-After: espera del bloqueo de login (429, F2)
    # X-Enlace-Visita: enlace nuevo del plan de visita que lleva el QR del PDF (F12)
    expose_headers=[
        "X-Content-SHA256",
        "X-Huella-SHA256",
        "Content-Disposition",
        "Retry-After",
        "X-Enlace-Visita",
        "X-Enlace-Visita-Id",
        "X-Enlace-Visita-Nuevo",
        "X-Debe-Cambiar-Password",  # F27b: contraseña inicial pendiente de cambio
        "Deprecation",  # F13: alias obsoletos de `municipio`
        "Link",
    ],
)

# F13: alias obsoletos de `municipio` (ruta y parámetros) durante una versión.
# Se agrega al final: es el middleware más externo y traduce antes del enrutado.
app.add_middleware(DeprecatedAliases)


# Inclusión de enrutadores
app.include_router(simulaciones.router)
app.include_router(kpis.router)
app.include_router(red_router, prefix="/api/v1")
app.include_router(alertas_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(perfil_profesional_router, prefix="/api/v1")  # F27: perfil profesional
app.include_router(firmas_router, prefix="/api/v1")  # F27: firma electrónica
app.include_router(usuarios_router, prefix="/api/v1")  # F27b: gestión de usuarios
app.include_router(calibration_router, prefix="/api/v1")  # Fase 3A
app.include_router(scenarios_router, prefix="/api/v1")  # Fase 4A
app.include_router(balance_router)  # Fase 6A (prefix ya definido en router)
app.include_router(calidad_router)  # Fase 6B (prefix ya definido en router)
app.include_router(reportes_router)  # Fase 6C (prefix ya definido en router)
app.include_router(telemetria.router)  # Fase 7A (prefix ya definido en router)
app.include_router(tareas.router, prefix="/api/v1/tareas", tags=["Tareas Async"])
app.include_router(overview_router)
app.include_router(scada_control_router, prefix="/api/v1")  # Fase 10.4 Sprint 4
app.include_router(redes_router, prefix="/api/v1")
app.include_router(campo_router, prefix="/api/v1")  # Semana 2: mediciones de campo
app.include_router(auditoria_router, prefix="/api/v1")  # Semana 3: auditoría de proyectos
app.include_router(ia_router, prefix="/api/v1")  # F5
app.include_router(visitas_router, prefix="/api/v1")  # F12
app.include_router(contingency_router, prefix="/api/v1")  # E0m: modo contingencia
app.include_router(flow_zones_router, prefix="/api/v1")  # E0n: pérdidas por tramo
app.include_router(modules_router, prefix="/api/v1")  # Lanzador: módulos que requieren atención


SOLO_ADMIN = require_role(["admin"])


@app.get("/openapi.json", include_in_schema=False)
def openapi_admin(current_user: dict = Depends(SOLO_ADMIN)):
    """Esquema OpenAPI, solo para `admin` (F6)."""
    return JSONResponse(app.openapi())


@app.get("/docs", include_in_schema=False)
def docs_admin(current_user: dict = Depends(SOLO_ADMIN)):
    """Swagger UI, solo para `admin` (F6). Pide /openapi.json con la misma cookie."""
    return get_swagger_ui_html(openapi_url="/openapi.json", title=f"{app.title} - documentación")


@app.get("/redoc", include_in_schema=False)
def redoc_admin(current_user: dict = Depends(SOLO_ADMIN)):
    """ReDoc, solo para `admin` (F6)."""
    return get_redoc_html(openapi_url="/openapi.json", title=f"{app.title} - ReDoc")


@app.get("/health", tags=["system"])
def health_check(request: Request):
    """Health check enriquecido con rate limiting."""
    health_limiter.check(request)

    with rls.context(rls.SYSTEM):  # F13: estado de toda la instalación, sin datos de ninguna red
        health = get_health_status(version=app.version)

    if health["status"] == "healthy":
        status_code = 200
    elif health["status"] == "degraded":
        status_code = 200  # Sigue respondiendo pero degradado
    else:
        status_code = 503  # Service Unavailable

    return JSONResponse(content=health, status_code=status_code)
