# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Panel general del Centro de Operaciones (KPIs y línea de tiempo). La lógica vive en
``api.services.panel_general`` (F10a)."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import panel_general as svc

router = APIRouter(prefix="/api/v1/overview", tags=["Overview Dashboard"])


@router.get("/dashboard", response_model=None)
async def get_overview_dashboard(
    red_id: int | None = Query(1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Retorna los KPIs agregados para el dashboard general del Centro de Operaciones.
    Conecta con BD PostgreSQL para datos reales (Balance, Alertas, EPANET, N-HiTS, STUMPY).
    """
    return svc.tablero(db, red_id if red_id else 1)


@router.get("/timeline", response_model=None)
async def get_overview_timeline(
    red_id: int | None = Query(1),
    limit: int = Query(20),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Retorna el historial reciente del gemelo digital:
    Simulaciones, STUMPY, N-HiTS, Balance.
    """
    return svc.linea_de_tiempo(db, red_id if red_id else 1, limit)


@router.get("/series", response_model=None)
def get_overview_series(
    red_id: int = Query(1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """Series horarias de la última simulación (demanda y presión) para los minigráficos del resumen."""
    return svc.series_simulacion(db, red_id)
