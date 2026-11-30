# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Alertas Operativas
Fecha: 2025-01-15
Versión: 2.0.0

Descripción:
  Endpoints CRUD para gestión de alertas del sistema hidráulico.

  Seguridad: todos los endpoints exigen sesión y uno de los roles
  admin, operador, ingeniero o gerencia (require_role).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.alertas import AlertaCreate, AlertaUpdate
from api.services import alertas as svc

router = APIRouter(prefix="/alertas", tags=["Alertas"])

ROLES = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/", response_model=dict)
def listar_alertas(
    severidad: str | None = Query(None, pattern=r"^(info|warning|critical|alta)$"),
    tipo: str | None = Query(None),
    atendida: bool | None = Query(None),
    municipio_id: int | None = Query(None, description="Filtrar por municipio"),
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

    Semana 1: el filtro municipio_id ahora se aplica (antes se ignoraba y se
    mezclaban municipios) y cada alerta incluye las coordenadas REALES de su
    nodo (lat/lon desde nodos.geom, null si el nodo no tiene geometría).
    """
    return svc.listar(
        db,
        severidad=severidad,
        tipo=tipo,
        atendida=atendida,
        municipio_id=municipio_id,
        activa=activa,
        origen=origen,
        limit=limit,
        offset=offset,
    )


@router.get("/{alerta_id}", response_model=dict)
def get_alerta_detalle(
    alerta_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """Detalle completo de una alerta (404 si no existe)."""
    return svc.detalle(db, alerta_id)


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=dict)
def crear_alerta(
    alerta: AlertaCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """Crear una alerta manual (origen `manual`) a nombre del usuario de la sesión."""
    return svc.crear(db, alerta, current_user)


@router.patch("/{alerta_id}/atender", response_model=dict)
def marcar_alerta_atendida(
    alerta_id: int,
    update: AlertaUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES)),
) -> dict[str, Any]:
    """
    Marcar alerta como atendida. 404 si no existe, 400 si ya estaba atendida.

    Roles: admin, operador, ingeniero, gerencia.
    """
    return svc.atender(db, alerta_id, update, current_user)
