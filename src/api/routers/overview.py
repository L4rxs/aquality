# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Overview of the Operations Centre (KPIs and timeline). The logic lives in
``api.services.overview`` (F10a).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import overview as svc

router = APIRouter(prefix="/api/v1/overview", tags=["Overview Dashboard"])


@router.get("/dashboard", response_model=None)
async def get_overview_dashboard(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Retorna los KPIs agregados para el dashboard general del Centro de Operaciones.
    Conecta con BD PostgreSQL para datos reales (Balance, Alertas, EPANET, N-HiTS, STUMPY).
    """
    return svc.dashboard(db, network_id)


@router.get("/timeline", response_model=None)
async def get_overview_timeline(
    network_id: int = Query(..., ge=1),
    limit: int = Query(20),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Retorna el historial reciente del gemelo digital:
    Simulaciones, STUMPY, N-HiTS, Balance.
    """
    return svc.timeline(db, network_id, limit)


@router.get("/series", response_model=None)
def get_overview_series(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """Series horarias de la última simulación (demanda y presión) para los minigráficos del resumen."""
    return svc.simulation_series(db, network_id)
