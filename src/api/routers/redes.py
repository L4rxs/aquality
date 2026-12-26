# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
"Añadir red" (F25): subir → informe previo → confirmar.

El router solo recibe, valida y responde; la lógica y el SQL están en
`api.services.network_registration` y el análisis del archivo en `api.services.ingestion`.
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

ROLES_ALTA = ["admin", "ingeniero"]


@router.post(
    "/importaciones",
    status_code=202,
    response_model=None,
    summary="Sube un .inp y encola su informe previo",
)
async def subir_modelo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Guarda el archivo y encola el informe previo (codificación, unidades, coordenadas, diagnóstico,
    simulación de prueba). No crea ninguna red; el avance se sigue con ``GET /importaciones/{id}``."""
    contenido = await file.read()
    return network_registration.create_import(db, contenido, file.filename or "", current_user.get("id"))


@router.get("/importaciones/{importacion_id}", response_model=None, summary="Informe previo de una importación")
def ver_importacion(
    importacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Estado (``analizando``, ``error``, ``pendiente``…), progreso por etapa e informe previo."""
    return network_registration.get_import(db, importacion_id)


@router.post(
    "/importaciones/{importacion_id}/confirmar",
    status_code=202,
    response_model=None,
    summary="Confirma la importación: crea o reemplaza la red y encola su carga",
)
def confirmar_importacion(
    importacion_id: str,
    body: ConfirmImport,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Nombre, población, coordenadas y, solo si se eligió, la red a reemplazar con confirmación escrita."""
    resultado = network_registration.confirm(db, importacion_id, body, current_user)
    register(
        "red_reemplazada" if resultado["reemplazo"] else "red_importada",
        request=request,
        user=current_user,
        detail={
            "red_id": resultado["red_id"],
            "codigo": resultado["codigo_red"],
            "importacion_id": resultado["importacion_id"],
        },
    )
    return resultado


@router.post("/importaciones/{importacion_id}/descartar", response_model=None, summary="Descarta una importación")
def descartar_importacion(
    importacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """No se crea nada y el archivo se borra de la base."""
    return network_registration.discard(db, importacion_id)


@router.get("/existentes", response_model=None, summary="Redes que se pueden reemplazar")
def redes_existentes(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> list[dict[str, Any]]:
    """Nombre, nodos y fecha de cada red, para elegir explícitamente cuál reemplazar."""
    return network_registration.existing_networks(db)


@router.get("/sistemas-coordenadas", response_model=None, summary="Catálogo MAGNA-SIRGAS y WGS84")
def sistemas_coordenadas(current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA))) -> list[dict[str, Any]]:
    """Sistemas soportados, verificados contra pyproj."""
    return network_registration.coordinate_systems()


@router.patch("/{red_id}", response_model=None, summary="Edita población, departamento o marca de demostración")
def editar_red(
    red_id: int,
    body: EditNetwork,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Cambios después del alta (la población se puede corregir; F13)."""
    red = network_registration.edit_network(db, red_id, body)
    register("red_editada", request=request, user=current_user, detail={"red_id": red_id, **body.model_dump()})
    return red


# ─── Catálogo de redes (antes /api/v1/municipios, alias obsoleto en api.core.compat) ───
# Van al final: `/{red_id:int}` no debe tapar las rutas fijas de arriba.

ROLES_LECTURA = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/", response_model=list[NetworkOut], summary="Redes activas de la organización")
def listar_redes(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_LECTURA)),
) -> list[dict[str, Any]]:
    """Redes activas visibles para el usuario (RLS: solo las de su organización)."""
    return networks.list_active(db)


@router.get("/{red_id:int}", response_model=NetworkOut, summary="Detalle de una red")
def obtener_red(
    red_id: int,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """Detalle de una red por id; 404 si no existe o es de otra organización."""
    result = networks.get_by_id(db, red_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Red hidráulica con id {red_id} no encontrada"
        )
    return result


@router.get("/{red_id:int}/sectores", response_model=None, summary="Sectores hidráulicos de una red (GeoJSON)")
def sectores_red(
    red_id: int,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_LECTURA)),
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
def crear_red(
    body: NetworkBase,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Crea una red vacía en la organización del usuario."""
    nueva = networks.create(db, body.model_dump())
    if not nueva:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error al insertar la red")
    return nueva
