# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Losses per stretch between bulk meters (E0n). Logic lives in ``api.services.flow_zones``."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.flow_zones import (
    AvailableMeters,
    NetworkFlowBalance,
    ToleranceUpdate,
    ZoneCreate,
    ZoneCreated,
    ZonePipes,
)
from api.services import flow_zones as svc

router = APIRouter(prefix="/flow-zones", tags=["Pérdidas por tramo"])

VIEW = ["admin", "gerencia", "ingeniero", "operador"]
EDIT = ["admin", "ingeniero"]


@router.get("", summary="Balance de cada tramo entre macromedidores, de mayor a menor pérdida")
def get_balance(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(VIEW)),
) -> NetworkFlowBalance:
    """
    Entrada menos salida menos consumo de las últimas 24 horas y de los últimos 7 días.
    Entrada y salida son medidas; el consumo es estimado con la última simulación. Si falta
    una lectura, ese periodo no tiene resultado (`null`).
    """
    return NetworkFlowBalance(**svc.balance(db, network_id))


@router.get("/meters", summary="Medidores de caudal de la red y las tuberías que pueden medir")
def get_meters(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(VIEW)),
) -> AvailableMeters:
    """Nodos con lecturas de caudal en los últimos 7 días."""
    return AvailableMeters(**svc.available_meters(db, network_id))


@router.get("/map", summary="Tuberías de cada tramo (GeoJSON)")
def get_map(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(VIEW)),
) -> ZonePipes:
    return ZonePipes(**svc.zone_pipes(db, network_id))


@router.post("", status_code=201, summary="Definir un tramo")
def create_zone(
    data: ZoneCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT)),
) -> ZoneCreated:
    """Se rechaza si el agua puede entrar o salir del tramo sin pasar por sus medidores."""
    meters = [svc.Meter(**m.model_dump()) for m in data.meters]
    return ZoneCreated(id=svc.create(db, data.network_id, data.name, meters, current_user["id"]))


@router.put("/{zone_id}/tolerance", status_code=204, summary="Fijar la tolerancia de un tramo")
def put_tolerance(
    zone_id: int,
    data: ToleranceUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT)),
) -> None:
    """Criterio de un ingeniero civil: por debajo de este porcentaje, la diferencia no es pérdida."""
    svc.set_tolerance(db, zone_id, data.tolerance_pct, current_user["id"])


@router.delete("/{zone_id}", status_code=204, summary="Borrar un tramo")
def delete_zone(
    zone_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EDIT)),
) -> None:
    """Borra la definición; las lecturas de los medidores se conservan."""
    svc.delete(db, zone_id)
