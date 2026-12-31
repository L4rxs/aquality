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
from api.core.stored_json import to_stored
from api.deps import get_db
from api.schemas.network_elements import NetworkBase, NetworkOut
from api.schemas.networks import ConfirmImport, EditNetwork
from api.schemas.tool_endpoint_contracts import NetworkImportOut
from api.services import network_registration, networks

router = APIRouter(prefix="/networks", tags=["Redes"])

REGISTRATION_ROLES = ["admin", "ingeniero"]


@router.post(
    "/imports",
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
    simulación de prueba). No crea ninguna red; el avance se sigue con ``GET /imports/{id}``."""
    content = await file.read()
    return network_registration.create_import(db, content, file.filename or "", current_user.get("id"))


@router.get("/imports/{import_id}", response_model=NetworkImportOut, summary="Informe previo de una importación")
def view_import(
    import_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Estado (``analizando``, ``error``, ``pendiente``…), progreso por etapa e informe previo."""
    return network_registration.get_import(db, import_id)


@router.post(
    "/imports/{import_id}/confirm",
    status_code=202,
    response_model=None,
    summary="Confirma la importación: crea o reemplaza la red y encola su carga",
)
def confirm_import(
    import_id: str,
    body: ConfirmImport,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Nombre, población, coordenadas y, solo si se eligió, la red a reemplazar con confirmación escrita."""
    result = network_registration.confirm(db, import_id, body, current_user)
    register(
        "red_reemplazada" if result["replacement"] else "red_importada",
        request=request,
        user=current_user,
        detail={
            "red_id": result["network_id"],
            "codigo": result["network_code"],
            "importacion_id": result["import_id"],
        },
    )
    return result


@router.post("/imports/{import_id}/discard", response_model=None, summary="Descarta una importación")
def discard_import(
    import_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """No se crea nada y el archivo se borra de la base."""
    return network_registration.discard(db, import_id)


@router.get("/existing", response_model=None, summary="Redes que se pueden reemplazar")
def existing_networks(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> list[dict[str, Any]]:
    """Nombre, nodos y fecha de cada red, para elegir explícitamente cuál reemplazar."""
    return network_registration.existing_networks(db)


@router.get("/coordinate-systems", response_model=None, summary="Catálogo MAGNA-SIRGAS y WGS84")
def coordinate_systems(
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> list[dict[str, Any]]:
    """Sistemas soportados, verificados contra pyproj."""
    return network_registration.coordinate_systems()


@router.patch("/{network_id}", response_model=None, summary="Edita población, departamento o marca de demostración")
def edit_network(
    network_id: int,
    body: EditNetwork,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(REGISTRATION_ROLES)),
) -> dict[str, Any]:
    """Cambios después del alta (la población se puede corregir; F13)."""
    network = network_registration.edit_network(db, network_id, body)
    register(
        "red_editada", request=request, user=current_user, detail={"red_id": network_id, **to_stored(body.model_dump())}
    )
    return network


# ─── Network catalogue (formerly /api/v1/municipios) ───
# They go last: `/{network_id:int}` must not hide the fixed routes above.

READ_ROLES = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/", response_model=list[NetworkOut], summary="Redes activas de la organización")
def list_networks(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(READ_ROLES)),
) -> list[dict[str, Any]]:
    """Redes activas visibles para el usuario (RLS: solo las de su organización)."""
    return networks.list_active(db)


@router.get("/{network_id:int}", response_model=NetworkOut, summary="Detalle de una red")
def get_network(
    network_id: int,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Detalle de una red por id; 404 si no existe o es de otra organización."""
    result = networks.get_by_id(db, network_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Red hidráulica con id {network_id} no encontrada"
        )
    return result


@router.get("/{network_id:int}/sectors", response_model=None, summary="Sectores hidráulicos de una red (GeoJSON)")
def network_sectors(
    network_id: int,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Polígonos de los sectores activos de la red (F24a, mapa): pocos por red, sin la geometría de la red.

    404 si la red no existe o es de otra organización (RLS); sin sectores, colección vacía.
    """
    if not networks.get_by_id(db, network_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Red hidráulica con id {network_id} no encontrada"
        )
    return networks.sectors_geojson(db, network_id)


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
