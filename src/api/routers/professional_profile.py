# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Professional profile of the engineer who signs (F27).

GET  /professional-profile                      the user's profile and the purpose they accept
PUT  /professional-profile                      creates or updates it (back to pending validation)
GET  /professional-profile/all                admin: every profile and those that expire soon
POST /professional-profile/{id}/validation      admin: validates or rejects (never their own)
POST /professional-profile/{id}/activation      admin: deactivates (with a reason) or reactivates (F27b)
GET  /professional-profile/{id}/certificate     owner or admin
GET  /professional-profile/{id}/signature           owner or admin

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

router = APIRouter(prefix="/professional-profile", tags=["Perfil profesional y firma"])

PROFILE_ROLES = ["admin", "ingeniero"]


class ValidationIn(BaseModel):
    approve: bool
    reason: str | None = Field(None, max_length=500)


class ActivationIn(BaseModel):
    is_active: bool
    reason: str | None = Field(None, max_length=500)


@router.get("", response_model=None, summary="Mi Perfil")
def my_profile(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(PROFILE_ROLES))
) -> dict[str, Any]:
    """Perfil profesional del usuario actual (o ``profile: null``) y el texto de finalidad."""
    return service.get(db, current_user["id"])


@router.put("", response_model=None, summary="Guardar Perfil")
async def save_profile(
    request: Request,
    full_name: str = Form(..., min_length=5, max_length=200),
    profession: str = Form(..., min_length=3, max_length=120),
    license_number: str = Form(..., min_length=3, max_length=40),
    license_issued_on: date = Form(...),
    certificate_issued_on: date | None = Form(None),
    certificate_expires_on: date | None = Form(None),
    accepts_data_processing: bool = Form(False),
    certificate: UploadFile | None = File(None),
    signature: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(PROFILE_ROLES)),
) -> dict[str, Any]:
    """Crea o actualiza el perfil; queda pendiente de validación por un administrador."""
    p = service.save(
        db,
        current_user["id"],
        {
            "full_name": full_name,
            "profession": profession,
            "license_number": license_number,
            "license_issued_on": license_issued_on,
            "certificate_issued_on": certificate_issued_on,
            "certificate_expires_on": certificate_expires_on,
            "accepts_data_processing": accepts_data_processing,
        },
        await certificate.read() if certificate else None,
        await signature.read() if signature else None,
    )
    access_log.register(access_log.PROFILE_SAVED, request=request, user=current_user, detail={"perfil_id": p["id"]})
    return p


@router.get("/all", response_model=None, summary="Todos")
def all_items(db: Session = Depends(get_db), current_user: dict = Depends(require_role(["admin"]))) -> dict[str, Any]:
    """Admin: todos los perfiles (pendientes primero) y los certificados por vencer o vencidos."""
    return {**service.list_items(db), "expiring": service.expiring(db)}


@router.post("/{profile_id}/validation", response_model=None, summary="Validar")
def validate(
    profile_id: int,
    body: ValidationIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Admin: valida o rechaza un perfil pendiente (403 si es el propio).

    F27b: el intento fallido (validarse a sí mismo incluido) queda en la bitácora con su motivo.
    """
    try:
        p = service.validate(db, profile_id, current_user["id"], body.approve, body.reason)
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.PROFILE_VALIDATION_REJECTED,
            request=request,
            user=current_user,
            success=False,
            detail={"perfil_id": profile_id, "aprobar": body.approve, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.PROFILE_VALIDATED if body.approve else access_log.PROFILE_REJECTED,
        request=request,
        user=current_user,
        detail={"perfil_id": profile_id},
    )
    return p


@router.post("/{profile_id}/activation", response_model=None, summary="Activacion")
def activation(
    profile_id: int,
    body: ActivationIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Admin: desactiva (con motivo) o reactiva un perfil; los documentos firmados se conservan."""
    p = service.set_active(db, profile_id, current_user["id"], body.is_active, body.reason)
    access_log.register(
        access_log.PROFILE_REACTIVATED if body.is_active else access_log.PROFILE_DEACTIVATED,
        request=request,
        user=current_user,
        detail={"perfil_id": profile_id},
    )
    return p


def _file(db: Session, profile_id: int, which: Literal["certificado", "firma"], user: dict) -> Response:
    content, kind, name = service.file(db, profile_id, which, user["id"], user_role(user["id"]) == "admin")
    return Response(
        content,
        media_type=kind,
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@router.get("/{profile_id}/certificate", summary="Certificado")
def certificate(
    profile_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(PROFILE_ROLES))
) -> Response:
    """Certificado de vigencia (PDF): solo el titular o un admin."""
    return _file(db, profile_id, "certificado", current_user)


@router.get("/{profile_id}/signature", summary="Firma Escaneada")
def scanned_signature(
    profile_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(PROFILE_ROLES))
) -> Response:
    """Firma escaneada: solo el titular o un admin."""
    return _file(db, profile_id, "firma", current_user)
