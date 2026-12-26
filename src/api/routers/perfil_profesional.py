# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Perfil profesional del ingeniero que firma (F27).

GET  /perfil-profesional                      el perfil del usuario y la finalidad que acepta
PUT  /perfil-profesional                      crea o actualiza (vuelve a pendiente de validación)
GET  /perfil-profesional/todos                admin: todos los perfiles y los que vencen pronto
POST /perfil-profesional/{id}/validacion      admin: valida o rechaza (nunca el propio)
POST /perfil-profesional/{id}/activacion      admin: desactiva (con motivo) o reactiva (F27b)
GET  /perfil-profesional/{id}/certificado     titular o admin
GET  /perfil-profesional/{id}/firma           titular o admin

Datos personales (Ley 1581 de 2012): la bitácora guarda solo identificadores.
"""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.core import access_log
from api.core.errors import DomainError
from api.core.security import require_role, user_role
from api.deps import get_db
from api.services import perfil_profesional as servicio

router = APIRouter(prefix="/perfil-profesional", tags=["Perfil profesional y firma"])

ROLES_PERFIL = ["admin", "ingeniero"]


class ValidacionIn(BaseModel):
    aprobar: bool
    motivo: str | None = Field(None, max_length=500)


class ActivacionIn(BaseModel):
    activo: bool
    motivo: str | None = Field(None, max_length=500)


@router.get("", response_model=None)
def mi_perfil(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_PERFIL))
) -> dict[str, Any]:
    """Perfil profesional del usuario actual (o ``perfil: null``) y el texto de finalidad."""
    return servicio.obtener(db, current_user["id"])


@router.put("", response_model=None)
async def guardar_perfil(
    request: Request,
    nombre_completo: str = Form(..., min_length=5, max_length=200),
    profesion: str = Form(..., min_length=3, max_length=120),
    matricula: str = Form(..., min_length=3, max_length=40),
    matricula_expedida: date = Form(...),
    certificado_expedido: date | None = Form(None),
    certificado_vence: date | None = Form(None),
    acepto_tratamiento: bool = Form(False),
    certificado: UploadFile | None = File(None),
    firma: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_PERFIL)),
) -> dict[str, Any]:
    """Crea o actualiza el perfil; queda pendiente de validación por un administrador."""
    p = servicio.guardar(
        db,
        current_user["id"],
        {
            "nombre_completo": nombre_completo,
            "profesion": profesion,
            "matricula": matricula,
            "matricula_expedida": matricula_expedida,
            "certificado_expedido": certificado_expedido,
            "certificado_vence": certificado_vence,
            "acepto_tratamiento": acepto_tratamiento,
        },
        await certificado.read() if certificado else None,
        await firma.read() if firma else None,
    )
    access_log.register(access_log.PROFILE_SAVED, request=request, user=current_user, detail={"perfil_id": p["id"]})
    return p


@router.get("/todos", response_model=None)
def todos(db: Session = Depends(get_db), current_user: dict = Depends(require_role(["admin"]))) -> dict[str, Any]:
    """Admin: todos los perfiles (pendientes primero) y los certificados por vencer o vencidos."""
    return {**servicio.listar(db), "por_vencer": servicio.por_vencer(db)}


@router.post("/{perfil_id}/validacion", response_model=None)
def validar(
    perfil_id: int,
    body: ValidacionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Admin: valida o rechaza un perfil pendiente (403 si es el propio).

    F27b: el intento fallido (validarse a sí mismo incluido) queda en la bitácora con su motivo.
    """
    try:
        p = servicio.validar(db, perfil_id, current_user["id"], body.aprobar, body.motivo)
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.PROFILE_VALIDATION_REJECTED,
            request=request,
            user=current_user,
            success=False,
            detail={"perfil_id": perfil_id, "aprobar": body.aprobar, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.PROFILE_VALIDATED if body.aprobar else access_log.PROFILE_REJECTED,
        request=request,
        user=current_user,
        detail={"perfil_id": perfil_id},
    )
    return p


@router.post("/{perfil_id}/activacion", response_model=None)
def activacion(
    perfil_id: int,
    body: ActivacionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Admin: desactiva (con motivo) o reactiva un perfil; los documentos firmados se conservan."""
    p = servicio.cambiar_activo(db, perfil_id, current_user["id"], body.activo, body.motivo)
    access_log.register(
        access_log.PROFILE_REACTIVATED if body.activo else access_log.PROFILE_DEACTIVATED,
        request=request,
        user=current_user,
        detail={"perfil_id": perfil_id},
    )
    return p


def _archivo(db: Session, perfil_id: int, cual: Literal["certificado", "firma"], usuario: dict) -> Response:
    contenido, tipo, nombre = servicio.archivo(db, perfil_id, cual, usuario["id"], user_role(usuario["id"]) == "admin")
    return Response(
        contenido,
        media_type=tipo,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"', "Cache-Control": "no-store"},
    )


@router.get("/{perfil_id}/certificado")
def certificado(
    perfil_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_PERFIL))
) -> Response:
    """Certificado de vigencia (PDF): solo el titular o un admin."""
    return _archivo(db, perfil_id, "certificado", current_user)


@router.get("/{perfil_id}/firma")
def firma_escaneada(
    perfil_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_PERFIL))
) -> Response:
    """Firma escaneada: solo el titular o un admin."""
    return _archivo(db, perfil_id, "firma", current_user)
