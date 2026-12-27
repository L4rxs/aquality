# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Electronic signature of audit opinions and reports (F27; Law 527 of 1999 and Decree 2364 of 2012).

GET   /signatures                        signable documents (filter by status and type) and the declaration
GET   /signatures/{id}                   detail
GET   /signatures/{id}/pdf               current PDF (the signed one if any), checked against its SHA-256
POST  /signatures/{id}/sign            sign: accepted declaration + password reauthentication
PATCH /signatures/{id}                   changes the title of a pending one; a signed one is immutable (409)
POST  /signatures/{id}/void            voids a signed one with a reason and issues its pending replacement
GET   /signatures/rules/endorsement            current version of the rule set, its endorsement and the history
POST  /signatures/rules/endorsement            endorse the current version: validated profile + declaration + password
POST  /signatures/rules/endorsement/{id}/revoke  revokes an endorsement: reason + password (its author or an admin; F27b)

The public verification by QR is still GET /audits/verify/{fingerprint}
(and its old address, the one printed in the QR codes: GET /auditoria/verificar/{huella}).
Everything is recorded in the log, with no personal data in the detail.
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.core import access_log
from api.core.errors import DomainError
from api.core.security import require_role, user_role
from api.deps import get_db
from api.services import rule_endorsements
from api.services import signature as service

router = APIRouter(prefix="/signatures", tags=["Perfil profesional y firma"])

SIGNING_ROLES = ["admin", "ingeniero"]
READ_ROLES = ["admin", "ingeniero", "gerencia"]


class SignIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)
    accepts_statement: bool


class ModifyIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=300)


class VoidIn(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)


class RevokeEndorsementIn(BaseModel):
    reason: str = Field(..., min_length=5, max_length=1000)
    password: str = Field(..., min_length=1, max_length=200)


class EndorseIn(BaseModel):
    rules_version: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=1, max_length=200)
    accepts_statement: bool


@router.get("", response_model=None, summary="Listar")
def list_items(
    status: Literal["pendiente_firma", "firmado", "anulado"] | None = Query(None),
    type: Literal["dictamen_auditoria", "reporte_regulatorio"] | None = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """Documentos firmables, los más recientes primero, y el texto de la declaración de responsabilidad."""
    return service.list_items(db, status, type)


@router.get("/rules/endorsement", response_model=None, summary="Estado Aval")
def endorsement_status(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Versión vigente del conjunto de reglas de auditoría y si un ingeniero validado la avaló."""
    return rule_endorsements.status(db)


@router.post("/rules/endorsement", response_model=None, summary="Avalar")
def endorse(
    body: EndorseIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SIGNING_ROLES)),
) -> dict[str, Any]:
    """Aval de la versión vigente; 409 si la versión cambió mientras se revisaba o si ya la avaló."""
    try:
        r = rule_endorsements.endorse(db, current_user["id"], body.password, body.accepts_statement, body.rules_version)
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.RULES_ENDORSED,
            request=request,
            user=current_user,
            success=False,
            detail={"reglas_version": body.rules_version, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.RULES_ENDORSED,
        request=request,
        user=current_user,
        detail={"reglas_version": r["rules_version"], "aval_id": r["endorsement"].get("endorsement_id")},
    )
    return r


@router.post("/rules/endorsement/{endorsement_id}/revoke", response_model=None, summary="Revocar Aval")
def revoke_endorsement(
    endorsement_id: int,
    body: RevokeEndorsementIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SIGNING_ROLES)),
) -> dict[str, Any]:
    """Revoca un aval con motivo y contraseña de nuevo (quien lo dio o un admin). Los dictámenes firmados no cambian."""
    try:
        r = rule_endorsements.revoke(
            db, endorsement_id, current_user["id"], user_role(current_user["id"]) == "admin", body.reason, body.password
        )
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.RULES_ENDORSEMENT_REVOKED,
            request=request,
            user=current_user,
            success=False,
            detail={"aval_id": endorsement_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.RULES_ENDORSEMENT_REVOKED, request=request, user=current_user, detail={"aval_id": endorsement_id}
    )
    return r


@router.get("/{doc_id}", response_model=None, summary="Detalle")
def detail(
    doc_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))
) -> dict[str, Any]:
    """Detalle de un documento firmable."""
    return service.detail(db, doc_id)


@router.get("/{doc_id}/pdf")
def pdf(doc_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(READ_ROLES))) -> Response:
    """PDF vigente del documento; 409 si el archivo no coincide con su SHA-256."""
    content, sha, name = service.pdf(db, doc_id)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "X-Content-SHA256": sha},
    )


@router.post("/{doc_id}/sign", response_model=None, summary="Firmar")
def sign(
    doc_id: int,
    body: SignIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SIGNING_ROLES)),
) -> dict[str, Any]:
    """Firma un documento pendiente: declaración aceptada y contraseña de nuevo; 409 si ya está firmado."""
    try:
        d = service.sign(db, doc_id, current_user["id"], body.password, body.accepts_statement)
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.DOCUMENT_SIGNATURE_FAILED,
            request=request,
            user=current_user,
            success=False,
            detail={"documento_id": doc_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.DOCUMENT_SIGNED,
        request=request,
        user=current_user,
        detail={"documento_id": doc_id, "tipo": d["type"], "huella_firma": d["signature_hash"]},
    )
    return d


@router.patch("/{doc_id}", response_model=None, summary="Modificar")
def modify(
    doc_id: int,
    body: ModifyIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SIGNING_ROLES)),
) -> dict[str, Any]:
    """Cambia el título de un documento pendiente; si está firmado, la base lo rechaza (409)."""
    try:
        return service.modify_title(db, doc_id, body.title)
    except DomainError as e:
        if e.status == 409:
            access_log.register(
                access_log.DOCUMENT_CHANGE_REJECTED,
                request=request,
                user=current_user,
                success=False,
                detail={"documento_id": doc_id},
            )
        raise


@router.post("/{doc_id}/void", response_model=None, summary="Anular")
def void(
    doc_id: int,
    body: VoidIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SIGNING_ROLES)),
) -> dict[str, Any]:
    """Anula un documento firmado (quien firmó o un admin) y emite su reemplazo pendiente de firma."""
    r = service.void_and_replace(db, doc_id, current_user["id"], user_role(current_user["id"]) == "admin", body.reason)
    access_log.register(
        access_log.DOCUMENT_VOIDED,
        request=request,
        user=current_user,
        detail={"documento_id": doc_id, "reemplazo_id": r["replacement"]["id"]},
    )
    return r
