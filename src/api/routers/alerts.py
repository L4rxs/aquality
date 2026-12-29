# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Operational alerts: CRUD endpoints for the alerts of the hydraulic system.

Every endpoint requires a session and one of the roles admin, operador, ingeniero or
gerencia (require_role).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.alerts import AlertCreate, AlertUpdate
from api.services import alerts as svc

router = APIRouter(prefix="/alerts", tags=["Alertas"])

ROLES = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/", response_model=dict, summary="Listar Alertas")
def list_alerts(
    severity: str | None = Query(None, pattern=r"^(info|warning|critical|alta)$"),
    type: str | None = Query(None),
    is_acknowledged: bool | None = Query(None),
    network_id: int | None = Query(None, description="Filtrar por red"),
    is_active: bool | None = Query(None, description="True = solo alertas vigentes"),
    origin: str | None = Query(
        None,
        pattern=r"^(simulacion|telemetria|ia_telemetria|ia_sobre_simulacion|analitica|manual)$",
        description="simulacion, telemetria, ia_telemetria, ia_sobre_simulacion, analitica o manual",
    ),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """
    Lista alertas paginadas con filtros opcionales.

    Semana 1: el filtro network_id ahora se aplica (antes se ignoraba y se
    mezclaban redes) y cada alerta incluye las coordenadas REALES de su
    nodo (lat/lon desde nodos.geom, null si el nodo no tiene geometría).
    """
    return svc.list_items(
        db,
        severity=severity,
        kind=type,
        acknowledged=is_acknowledged,
        network_id=network_id,
        active=is_active,
        source=origin,
        limit=limit,
        offset=offset,
    )


@router.get("/{alert_id}", response_model=dict, summary="Get Alerta Detalle")
def get_alert_detail(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """Detalle completo de una alerta (404 si no existe)."""
    return svc.detail(db, alert_id)


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=dict, summary="Crear Alerta")
def create_alert(
    alert: AlertCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """Crear una alerta manual (origen `manual`) a nombre del usuario de la sesión."""
    return svc.create(db, alert, current_user)


@router.patch("/{alert_id}/acknowledge", response_model=dict, summary="Marcar Alerta Atendida")
def mark_alert_acknowledged(
    alert_id: int,
    update: AlertUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """
    Marcar alerta como atendida. 404 si no existe, 400 si ya estaba atendida.

    Roles: admin, operador, ingeniero, gerencia.
    """
    return svc.attend(db, alert_id, update, current_user)
