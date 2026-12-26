# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
"Añadir red" (F25): upload → preliminary report → confirm.

The router only receives, validates and answers; the logic and the SQL are in
`api.services.network_registration` and the file analysis in `api.services.ingestion`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session

from api.core.access_log import register
from api.core.security import require_role
from api.deps import get_db
from api.schemas.network_elements import NetworkBase, NetworkOut
from api.schemas.networks import ConfirmImport, EditNetwork
from api.services import network_registration, networks

router = APIRouter(prefix="/redes", tags=["Redes"])

REGISTRATION_ROLES = ["admin", "ingeniero"]


@router.post(
    "/importaciones",
    status_code=202,
    response_model=None,
    summary="Sube un .inp y encola su informe previo",
)
async def upload_model(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Guarda el archivo y encola el informe previo (codificación, unidades, coordenadas, diagnóstico,
    simulación de prueba). No crea ninguna red; el avance se sigue con ``GET /importaciones/{id}``."""
    content = await file.read()
    return network_registration.create_import(db, content, file.filename or "", current_user.get("id"))


@router.get("/importaciones/{importacion_id}", response_model=None, summary="Informe previo de una importación")
def view_import(
    importacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Estado (``analizando``, ``error``, ``pendiente``…), progreso por etapa e informe previo."""
    return network_registration.get_import(db, importacion_id)


@router.post(
    "/importaciones/{importacion_id}/confirmar",
    status_code=202,
    response_model=None,
    summary="Confirma la importación: crea o reemplaza la red y encola su carga",
)
def confirm_import(
    importacion_id: str,
    body: ConfirmImport,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Nombre, población, coordenadas y, solo si se eligió, la red a reemplazar con confirmación escrita."""
    result = network_registration.confirm(db, importacion_id, body, current_user)
    register(
        "red_reemplazada" if result["reemplazo"] else "red_importada",
        request=request,
        user=current_user,
        detail={
            "red_id": result["red_id"],
            "codigo": result["codigo_red"],
            "importacion_id": result["importacion_id"],
        },
    )
    return result


@router.post("/importaciones/{importacion_id}/descartar", response_model=None, summary="Descarta una importación")
def discard_import(
    importacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """No se crea nada y el archivo se borra de la base."""
    return network_registration.discard(db, importacion_id)


@router.get("/existentes", response_model=None, summary="Redes que se pueden reemplazar")
def existing_networks(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> list[dict[str, Any]]:
    """Nombre, nodos y fecha de cada red, para elegir explícitamente cuál reemplazar."""
    return network_registration.existing_networks(db)


@router.get("/sistemas-coordenadas", response_model=None, summary="Catálogo MAGNA-SIRGAS y WGS84")
def coordinate_systems(
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> list[dict[str, Any]]:
    """Sistemas soportados, verificados contra pyproj."""
    return network_registration.coordinate_systems()


@router.patch("/{red_id}", response_model=None, summary="Edita población, departamento o marca de demostración")
def edit_network(
    red_id: int,
    body: EditNetwork,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Cambios después del alta (la población se puede corregir; F13)."""
    network = network_registration.edit_network(db, red_id, body)
    register("red_editada", request=request, user=current_user, detail={"red_id": red_id, **body.model_dump()})
    return network


# ─── Network catalogue (formerly /api/v1/municipios, a deprecated alias in api.core.compat) ───
# They go last: `/{red_id:int}` must not hide the fixed routes above.

READ_ROLES = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/", response_model=list[NetworkOut], summary="Redes activas de la organización")
def list_networks(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(READ_ROLES)),
) -> list[dict[str, Any]]:
    """Redes activas visibles para el usuario (RLS: solo las de su organización)."""
    return networks.list_active(db)


@router.get("/{red_id:int}", response_model=NetworkOut, summary="Detalle de una red")
def get_network(
    red_id: int,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Detalle de una red por id; 404 si no existe o es de otra organización."""
    result = networks.get_by_id(db, red_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Red hidráulica con id {red_id} no encontrada"
        )
    return result


@router.get("/{red_id:int}/sectores", response_model=None, summary="Sectores hidráulicos de una red (GeoJSON)")
def network_sectors(
    red_id: int,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Polígonos de los sectores activos de la red (F24a, mapa): pocos por red, sin la geometría de la red.

    404 si la red no existe o es de otra organización (RLS); sin sectores, colección vacía.
    """
    if not networks.get_by_id(db, red_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Red hidráulica con id {red_id} no encontrada"
        )
    return networks.sectors_geojson(db, red_id)


@router.post("/", response_model=NetworkOut, status_code=status.HTTP_201_CREATED, summary="Crea una red vacía")
def create_network(
    body: NetworkBase,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Crea una red vacía en la organización del usuario."""
    new_item = networks.create(db, body.model_dump())
    if not new_item:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error al insertar la red")
    return new_item
