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

router = APIRouter(prefix="/alertas", tags=["Alertas"])

ROLES = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/", response_model=dict, summary="Listar Alertas")
def list_alerts(
    severidad: str | None = Query(None, pattern=r"^(info|warning|critical|alta)$"),
    tipo: str | None = Query(None),
    atendida: bool | None = Query(None),
    red_id: int | None = Query(None, description="Filtrar por red"),
    activa: bool | None = Query(None, description="True = solo alertas vigentes"),
    origen: str | None = Query(
        None,
        pattern=r"^(simulacion|telemetria|ia_telemetria|ia_sobre_simulacion|manual)$",
        description="simulacion, telemetria, ia_telemetria, ia_sobre_simulacion o manual",
    ),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """
    Lista alertas paginadas con filtros opcionales.

    Semana 1: el filtro red_id ahora se aplica (antes se ignoraba y se
    mezclaban redes) y cada alerta incluye las coordenadas REALES de su
    nodo (lat/lon desde nodos.geom, null si el nodo no tiene geometría).
    """
    return svc.list_items(
        db,
        severity=severidad,
        kind=tipo,
        acknowledged=atendida,
        network_id=red_id,
        active=activa,
        source=origen,
        limit=limit,
        offset=offset,
    )


@router.get("/{alerta_id}", response_model=dict, summary="Get Alerta Detalle")
def get_alert_detail(
    alerta_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """Detalle completo de una alerta (404 si no existe)."""
    return svc.detail(db, alerta_id)


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=dict, summary="Crear Alerta")
def create_alert(
    alert: AlertCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """Crear una alerta manual (origen `manual`) a nombre del usuario de la sesión."""
    return svc.create(db, alert, current_user)


@router.patch("/{alerta_id}/atender", response_model=dict, summary="Marcar Alerta Atendida")
def mark_alert_acknowledged(
    alerta_id: int,
    update: AlertUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """
    Marcar alerta como atendida. 404 si no existe, 400 si ya estaba atendida.

    Roles: admin, operador, ingeniero, gerencia.
    """
    return svc.attend(db, alerta_id, update, current_user)
