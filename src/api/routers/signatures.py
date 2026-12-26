# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Firma electrónica de dictámenes y reportes (F27; Ley 527 de 1999 y Decreto 2364 de 2012).

GET   /firmas                        documentos firmables (filtro por estado y tipo) y la declaración
GET   /firmas/{id}                   detalle
GET   /firmas/{id}/pdf               PDF vigente (el firmado si lo hay), verificado contra su SHA-256
POST  /firmas/{id}/firmar            firma: declaración aceptada + reautenticación con contraseña
PATCH /firmas/{id}                   cambia el título de un pendiente; un firmado es inmutable (409)
POST  /firmas/{id}/anular            anula un firmado con motivo y emite su reemplazo pendiente
GET   /firmas/reglas/aval            versión vigente del conjunto de reglas, su aval y el historial
POST  /firmas/reglas/aval            aval de la versión vigente: perfil validado + declaración + contraseña
POST  /firmas/reglas/aval/{id}/revocar  revoca un aval con motivo (quien lo dio o un admin; F27b)

La verificación pública por QR sigue en GET /auditoria/verificar/{huella}.
Todo queda en la bitácora, sin datos personales en el detalle.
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
from api.services import signature as servicio

router = APIRouter(prefix="/firmas", tags=["Perfil profesional y firma"])

ROLES_FIRMA = ["admin", "ingeniero"]
ROLES_LECTURA = ["admin", "ingeniero", "gerencia"]


class FirmarIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)
    acepta_declaracion: bool


class ModificarIn(BaseModel):
    titulo: str = Field(..., min_length=3, max_length=300)


class AnularIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=1000)


class RevocarAvalIn(BaseModel):
    motivo: str = Field(..., min_length=5, max_length=1000)


class AvalarIn(BaseModel):
    reglas_version: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=1, max_length=200)
    acepta_declaracion: bool


@router.get("", response_model=None)
def listar(
    estado: Literal["pendiente_firma", "firmado", "anulado"] | None = Query(None),
    tipo: Literal["dictamen_auditoria", "reporte_regulatorio"] | None = Query(None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """Documentos firmables, los más recientes primero, y el texto de la declaración de responsabilidad."""
    return servicio.list_items(db, estado, tipo)


@router.get("/reglas/aval", response_model=None)
def estado_aval(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Versión vigente del conjunto de reglas de auditoría y si un ingeniero validado la avaló."""
    return rule_endorsements.status(db)


@router.post("/reglas/aval", response_model=None)
def avalar(
    body: AvalarIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_FIRMA)),
) -> dict[str, Any]:
    """Aval de la versión vigente; 409 si la versión cambió mientras se revisaba o si ya la avaló."""
    try:
        r = rule_endorsements.endorse(
            db, current_user["id"], body.password, body.acepta_declaracion, body.reglas_version
        )
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.RULES_ENDORSED,
            request=request,
            user=current_user,
            success=False,
            detail={"reglas_version": body.reglas_version, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.RULES_ENDORSED,
        request=request,
        user=current_user,
        detail={"reglas_version": r["reglas_version"], "aval_id": r["aval"].get("aval_id")},
    )
    return r


@router.post("/reglas/aval/{aval_id}/revocar", response_model=None)
def revocar_aval(
    aval_id: int,
    body: RevocarAvalIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_FIRMA)),
) -> dict[str, Any]:
    """Revoca un aval con motivo (quien lo dio o un admin). Los dictámenes firmados no cambian."""
    try:
        r = rule_endorsements.revoke(
            db, aval_id, current_user["id"], user_role(current_user["id"]) == "admin", body.motivo
        )
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.RULES_ENDORSEMENT_REVOKED,
            request=request,
            user=current_user,
            success=False,
            detail={"aval_id": aval_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.RULES_ENDORSEMENT_REVOKED, request=request, user=current_user, detail={"aval_id": aval_id}
    )
    return r


@router.get("/{doc_id}", response_model=None)
def detalle(
    doc_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> dict[str, Any]:
    """Detalle de un documento firmable."""
    return servicio.detail(db, doc_id)


@router.get("/{doc_id}/pdf")
def pdf(
    doc_id: int, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ROLES_LECTURA))
) -> Response:
    """PDF vigente del documento; 409 si el archivo no coincide con su SHA-256."""
    contenido, sha, nombre = servicio.pdf(db, doc_id)
    return Response(
        contenido,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"', "X-Content-SHA256": sha},
    )


@router.post("/{doc_id}/firmar", response_model=None)
def firmar(
    doc_id: int,
    body: FirmarIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_FIRMA)),
) -> dict[str, Any]:
    """Firma un documento pendiente: declaración aceptada y contraseña de nuevo; 409 si ya está firmado."""
    try:
        d = servicio.sign(db, doc_id, current_user["id"], body.password, body.acepta_declaracion)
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
        detail={"documento_id": doc_id, "tipo": d["tipo"], "huella_firma": d["huella_firma"]},
    )
    return d


@router.patch("/{doc_id}", response_model=None)
def modificar(
    doc_id: int,
    body: ModificarIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_FIRMA)),
) -> dict[str, Any]:
    """Cambia el título de un documento pendiente; si está firmado, la base lo rechaza (409)."""
    try:
        return servicio.modify_title(db, doc_id, body.titulo)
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


@router.post("/{doc_id}/anular", response_model=None)
def anular(
    doc_id: int,
    body: AnularIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_FIRMA)),
) -> dict[str, Any]:
    """Anula un documento firmado (quien firmó o un admin) y emite su reemplazo pendiente de firma."""
    r = servicio.void_and_replace(db, doc_id, current_user["id"], user_role(current_user["id"]) == "admin", body.motivo)
    access_log.register(
        access_log.DOCUMENT_VOIDED,
        request=request,
        user=current_user,
        detail={"documento_id": doc_id, "reemplazo_id": r["reemplazo"]["id"]},
    )
    return r
