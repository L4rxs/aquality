# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
"Añadir red" (F25): subir → informe previo → confirmar.

El router solo recibe, valida y responde; la lógica y el SQL están en
`api.services.redes_alta` y el análisis del archivo en `api.services.ingesta`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from api.core.bitacora import registrar
from api.core.security import require_role
from api.deps import get_db
from api.schemas.redes import ConfirmarImportacion, EditarRed
from api.services import redes_alta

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
    return redes_alta.crear_importacion(db, contenido, file.filename or "", current_user.get("id"))


@router.get("/importaciones/{importacion_id}", response_model=None, summary="Informe previo de una importación")
def ver_importacion(
    importacion_id: str,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Estado (``analizando``, ``error``, ``pendiente``…), progreso por etapa e informe previo."""
    return redes_alta.obtener_importacion(db, importacion_id)


@router.post(
    "/importaciones/{importacion_id}/confirmar",
    status_code=202,
    response_model=None,
    summary="Confirma la importación: crea o reemplaza la red y encola su carga",
)
def confirmar_importacion(
    importacion_id: str,
    body: ConfirmarImportacion,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Nombre, población, coordenadas y, solo si se eligió, la red a reemplazar con confirmación escrita."""
    resultado = redes_alta.confirmar(db, importacion_id, body, current_user)
    registrar(
        "red_reemplazada" if resultado["reemplazo"] else "red_importada",
        request=request,
        usuario=current_user,
        detalle={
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
    return redes_alta.descartar(db, importacion_id)


@router.get("/existentes", response_model=None, summary="Redes que se pueden reemplazar")
def redes_existentes(
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> list[dict[str, Any]]:
    """Nombre, nodos y fecha de cada red, para elegir explícitamente cuál reemplazar."""
    return redes_alta.redes_existentes(db)


@router.get("/sistemas-coordenadas", response_model=None, summary="Catálogo MAGNA-SIRGAS y WGS84")
def sistemas_coordenadas(current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA))) -> list[dict[str, Any]]:
    """Sistemas soportados, verificados contra pyproj."""
    return redes_alta.sistemas_de_coordenadas()


@router.patch("/{red_id}", response_model=None, summary="Edita población, departamento o marca de demostración")
def editar_red(
    red_id: int,
    body: EditarRed,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict[str, Any] = Depends(require_role(ROLES_ALTA)),
) -> dict[str, Any]:
    """Cambios después del alta (la población se puede corregir; F13)."""
    red = redes_alta.editar_red(db, red_id, body)
    registrar("red_editada", request=request, usuario=current_user, detalle={"red_id": red_id, **body.model_dump()})
    return red
