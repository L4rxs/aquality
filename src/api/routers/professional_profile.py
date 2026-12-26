# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Professional profile of the engineer who signs (F27).

GET  /perfil-profesional                      the user's profile and the purpose they accept
PUT  /perfil-profesional                      creates or updates it (back to pending validation)
GET  /perfil-profesional/todos                admin: every profile and those that expire soon
POST /perfil-profesional/{id}/validacion      admin: validates or rejects (never their own)
POST /perfil-profesional/{id}/activacion      admin: deactivates (with a reason) or reactivates (F27b)
GET  /perfil-profesional/{id}/certificado     owner or admin
GET  /perfil-profesional/{id}/firma           owner or admin

Personal data (Law 1581 of 2012): the log only stores identifiers.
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
from api.services import professional_profile as service

router = APIRouter(prefix="/perfil-profesional", tags=["Perfil profesional y firma"])

PROFILE_ROLES = ["admin", "ingeniero"]


class ValidationIn(BaseModel):
    aprobar: bool
    motivo: str | None = Field(None, max_length=500)


class ActivationIn(BaseModel):
    activo: bool
    motivo: str | None = Field(None, max_length=500)


@router.get("", response_model=None, summary="Mi Perfil")
def my_profile(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(PROFILE_ROLES))
) -> dict[str, Any]:
    """Perfil profesional del usuario actual (o ``perfil: null``) y el texto de finalidad."""
    return service.get(db, current_user["id"])


@router.put("", response_model=None, summary="Guardar Perfil")
async def save_profile(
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
    current_user: dict = Depends(require_role(PROFILE_ROLES)),
) -> dict[str, Any]:
    """Crea o actualiza el perfil; queda pendiente de validación por un administrador."""
    p = service.save(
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


@router.get("/todos", response_model=None, summary="Todos")
def all_items(db: Session = Depends(get_db), current_user: dict = Depends(require_role(["admin"]))) -> dict[str, Any]:
    """Admin: todos los perfiles (pendientes primero) y los certificados por vencer o vencidos."""
    return {**service.list_items(db), "por_vencer": service.expiring(db)}


@router.post("/{perfil_id}/validacion", response_model=None, summary="Validar")
def validate(
    perfil_id: int,
    body: ValidationIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Admin: valida o rechaza un perfil pendiente (403 si es el propio).

    F27b: el intento fallido (validarse a sí mismo incluido) queda en la bitácora con su motivo.
    """
    try:
        p = service.validate(db, perfil_id, current_user["id"], body.aprobar, body.motivo)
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


@router.post("/{perfil_id}/activacion", response_model=None, summary="Activacion")
def activation(
    perfil_id: int,
    body: ActivationIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Admin: desactiva (con motivo) o reactiva un perfil; los documentos firmados se conservan."""
    p = service.set_active(db, perfil_id, current_user["id"], body.activo, body.motivo)
    access_log.register(
        access_log.PROFILE_REACTIVATED if body.activo else access_log.PROFILE_DEACTIVATED,
        request=request,
        user=current_user,
        detail={"perfil_id": perfil_id},
    )
    return p


def _file(db: Session, profile_id: int, which: Literal["certificado", "firma"], user: dict) -> Response:
    content, kind, name = service.file(db, profile_id, which, user["id"], user_role(user["id"]) == "admin")
    return Response(
        content,
        media_type=kind,
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@router.get("/{perfil_id}/certificado", summary="Certificado")
def certificate(
    perfil_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(PROFILE_ROLES))
) -> Response:
    """Certificado de vigencia (PDF): solo el titular o un admin."""
    return _file(db, perfil_id, "certificado", current_user)


@router.get("/{perfil_id}/firma", summary="Firma Escaneada")
def scanned_signature(
    perfil_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(PROFILE_ROLES))
) -> Response:
    """Firma escaneada: solo el titular o un admin."""
    return _file(db, perfil_id, "firma", current_user)
