# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Panel general del Centro de Operaciones (KPIs y línea de tiempo). La lógica vive en
``api.services.panel_general`` (F10a)."""

from typing import Any

from fastapi import APIRouter, Depends, Query

from api.core.database import SessionLocal
from api.core.security import require_role
from api.services import panel_general as svc

router = APIRouter(prefix="/api/v1/overview", tags=["Overview Dashboard"])


@router.get("/dashboard", response_model=None)
async def get_overview_dashboard(
    municipio_id: int | None = Query(1), _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
) -> dict[str, Any]:
    """
    Retorna los KPIs agregados para el dashboard general del Centro de Operaciones.
    Conecta con BD PostgreSQL para datos reales (Balance, Alertas, EPANET, N-HiTS, STUMPY).
    """
    with SessionLocal() as db:
        return svc.tablero(db, municipio_id if municipio_id else 1)


@router.get("/timeline", response_model=None)
async def get_overview_timeline(
    municipio_id: int | None = Query(1),
    limit: int = Query(20),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Retorna el historial reciente del gemelo digital:
    Simulaciones, STUMPY, N-HiTS, Balance.
    """
    with SessionLocal() as db:
        return svc.linea_de_tiempo(db, municipio_id if municipio_id else 1, limit)
