# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import os
from contextlib import asynccontextmanager

import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import JSONResponse

from api.core import rls
from api.core.database import limit_statements
from api.core.health import get_health_status
from api.core.logging import log_requests, setup_logging
from api.core.problems import register as register_problem_handlers
from api.core.rate_limit import health_limiter
from api.core.security import require_role
from api.mcp.server import McpMountApp
from api.routers import (
    kpis,
    simulations,
    tasks,
    telemetry,  # Phase 7A
)
from api.routers.ai import router as ai_router  # F5: AI status per network
from api.routers.alerts import router as alerts_router
from api.routers.analytics import router as analytics_router  # E1a: demand forecast
from api.routers.assistant import router as assistant_router  # E3a
from api.routers.audit import printed_links as printed_links_router
from api.routers.audit import router as audit_router  # Week 3
from api.routers.auth import router as auth_router
from api.routers.balance import router as balance_router  # Phase 6A
from api.routers.calibration import router as calibration_router  # Phase 3A
from api.routers.contingency import router as contingency_router
from api.routers.field_measurements import router as field_router  # Week 2
from api.routers.flow_zones import router as flow_zones_router
from api.routers.modules import router as modules_router
from api.routers.network_elements import router as network_elements_router
from api.routers.networks import router as networks_router
from api.routers.overview import router as overview_router
from api.routers.professional_profile import router as professional_profile_router  # F27
from api.routers.quality import router as quality_router  # Phase 6B
from api.routers.reports import router as reports_router  # Phase 6C
from api.routers.scada_control import router as scada_control_router  # Phase 10.4
from api.routers.scenarios import router as scenarios_router  # Phase 4A
from api.routers.service_accounts import router as service_accounts_router  # E0c
from api.routers.signatures import router as signatures_router  # F27
from api.routers.tiles import router as tiles_router  # E0b: vector tiles of the map
from api.routers.tools import router as tools_router  # E2b: tools catalog and agent ledger
from api.routers.users import router as users_router  # F27b
from api.routers.visits import router as visits_router  # F12: field visit plans
from core.config import settings

# Configurar logs JSON
setup_logging()
logger = structlog.get_logger(__name__)

# E0b: only the process that serves the API cuts long queries; workers, `init`, migrations and backups never do
limit_statements(settings.db_statement_timeout_ms)

API_VERSION = "9.5.0"

# E2b (G-MCP-03): internal MCP server mounted at /mcp/ only when MCP_ENABLED=true
_mcp_mount = McpMountApp(api_version=API_VERSION) if settings.mcp_enabled else None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Life cycle of the app. Celery Beat schedules the hourly simulation."""
    logger.info("Aquality API iniciada. Schedulers gestionados por Celery Beat.")
    if _mcp_mount is not None:
        async with _mcp_mount.run():
            yield
    else:
        yield
    # scheduler.stop()  # Disabled
    logger.info("Aquality API detenida.")


# F6: the interactive documentation is no longer public. FastAPI does not publish /docs, /redoc or /openapi.json; they
# are served below as routes that require the `admin` role (session cookie or Bearer), so the cross-cutting F2 test
# covers them. Step 4 of the demo no longer uses it (/calibrations screen).
app = FastAPI(
    title="Aquality API",
    version=API_VERSION,
    description="Gemelo Digital Hidráulico",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# Structured logging middleware
app.middleware("http")(log_requests)

# Strict CORS configuration
cors_origins_str = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000,http://localhost:8000,http://localhost:5173,http://localhost:3002,http://127.0.0.1:3002,http://localhost:3003,http://127.0.0.1:3003",
)
CORS_ORIGINS = [origin.strip() for origin in cors_origins_str.split(",") if origin.strip()]

# F10a: errors in a single RFC 9457 format (application/problem+json)
register_problem_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,  # ✅ Only explicit origins
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
    # Integrity hashes of the PDFs (audit opinion and reports). Retry-After: wait of the login lockout (429, F2).
    # X-Visit-Link: new link of the visit plan carried by the QR of the PDF (F12)
    expose_headers=[
        "X-Content-SHA256",
        "X-Fingerprint-SHA256",
        "Content-Disposition",
        "Retry-After",
        "X-Visit-Link",
        "X-Visit-Link-Id",
        "X-Visit-Link-New",
        "X-Must-Change-Password",  # F27b: initial password still to be changed
    ],
)


# Routers
app.include_router(simulations.router)
app.include_router(kpis.router)
app.include_router(network_elements_router, prefix="/api/v1")
app.include_router(alerts_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(professional_profile_router, prefix="/api/v1")  # F27: perfil profesional
app.include_router(signatures_router, prefix="/api/v1")  # F27: electronic signature
app.include_router(users_router, prefix="/api/v1")  # F27b: user management
app.include_router(service_accounts_router, prefix="/api/v1")  # E0c: keys for other systems
app.include_router(calibration_router, prefix="/api/v1")  # Phase 3A
app.include_router(scenarios_router, prefix="/api/v1")  # Phase 4A
app.include_router(balance_router)  # Phase 6A (prefix already set in the router)
app.include_router(quality_router)  # Phase 6B (prefix already set in the router)
app.include_router(reports_router)  # Phase 6C (prefix already set in the router)
app.include_router(telemetry.router)  # Phase 7A (prefix already set in the router)
app.include_router(tasks.router, prefix="/api/v1/tasks", tags=["Tareas Async"])
app.include_router(overview_router)
app.include_router(scada_control_router, prefix="/api/v1")  # Phase 10.4 Sprint 4
app.include_router(networks_router, prefix="/api/v1")
app.include_router(field_router, prefix="/api/v1")  # Week 2: field measurements
app.include_router(printed_links_router, prefix="/api/v1")  # QR of the PDFs already delivered
app.include_router(audit_router, prefix="/api/v1")  # Week 3: project audit
app.include_router(ai_router, prefix="/api/v1")  # F5
app.include_router(analytics_router, prefix="/api/v1")  # E1a
app.include_router(visits_router, prefix="/api/v1")  # F12
app.include_router(contingency_router, prefix="/api/v1")  # E0m: modo contingencia
app.include_router(flow_zones_router, prefix="/api/v1")  # E0n: head loss per link
app.include_router(tiles_router, prefix="/api/v1")  # E0b
app.include_router(modules_router, prefix="/api/v1")  # Launcher: modules that need attention
app.include_router(assistant_router, prefix="/api/v1")  # E3a: off by default (ASSISTANT_ENABLED)
app.include_router(tools_router, prefix="/api/v1")  # E2b: tools catalog and agent ledger

if _mcp_mount is not None:
    app.mount("/mcp", _mcp_mount)


ADMIN_ONLY = require_role(["admin"])


@app.get("/openapi.json", include_in_schema=False)
def openapi_admin(current_user: dict = Depends(ADMIN_ONLY)):
    """Esquema OpenAPI, solo para `admin` (F6)."""
    return JSONResponse(app.openapi())


@app.get("/docs", include_in_schema=False)
def docs_admin(current_user: dict = Depends(ADMIN_ONLY)):
    """Swagger UI, solo para `admin` (F6). Pide /openapi.json con la misma cookie."""
    return get_swagger_ui_html(openapi_url="/openapi.json", title=f"{app.title} - documentación")


@app.get("/redoc", include_in_schema=False)
def redoc_admin(current_user: dict = Depends(ADMIN_ONLY)):
    """ReDoc, solo para `admin` (F6)."""
    return get_redoc_html(openapi_url="/openapi.json", title=f"{app.title} - ReDoc")


@app.get("/health", tags=["system"])
def health_check(request: Request):
    """Health check enriquecido con rate limiting."""
    health_limiter.check(request)

    with rls.context(rls.SYSTEM):  # F13: status of the whole installation, with no data of any network
        health = get_health_status(version=app.version)

    if health["status"] == "healthy":
        status_code = 200
    elif health["status"] == "degraded":
        status_code = 200  # Still answering, but degraded
    else:
        status_code = 503  # Service Unavailable

    return JSONResponse(content=health, status_code=status_code)
