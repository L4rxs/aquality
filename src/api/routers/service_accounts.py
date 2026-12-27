# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Service accounts: keys so that other systems connect to an organization (E0c). ``admin`` only.

GET   /service-accounts                    accounts of the organization, without their keys
POST  /service-accounts                    creates one; the only answer with the key
POST  /service-accounts/{id}/revocation    revokes it, with a reason

Creating and revoking ask for the password again. The three actions go into the access log, with the id
of the account and never its key.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from api.core import access_log
from api.core.errors import DomainError
from api.core.security import require_role
from api.deps import get_db
from api.schemas.service_accounts import RevocationIn, ServiceAccountIn
from api.services import service_accounts as service

router = APIRouter(prefix="/service-accounts", tags=["Cuentas de servicio"])

ADMIN_ONLY = ["admin"]


@router.get("", response_model=None, summary="Listar cuentas de servicio")
def list_items(
    request: Request, db: Session = Depends(get_db), current_user: dict = Depends(require_role(ADMIN_ONLY))
) -> dict[str, Any]:
    """Cuentas de servicio de la organización, sin sus claves: solo los primeros caracteres."""
    accounts = service.list_items(db)
    access_log.register(
        access_log.SERVICE_ACCOUNT_LISTED, request=request, user=current_user, detail={"total": len(accounts)}
    )
    return {"accounts": accounts}


@router.post("", status_code=status.HTTP_201_CREATED, response_model=None, summary="Crear cuenta de servicio")
def create(
    body: ServiceAccountIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ADMIN_ONLY)),
) -> dict[str, Any]:
    """Crea la cuenta y devuelve su clave (``token``) una sola vez: después no se puede consultar."""
    response.headers["Cache-Control"] = "no-store"
    try:
        account = service.create(
            db,
            current_user["id"],
            name=body.name,
            scopes=body.scopes,
            expires_at=body.expires_at,
            password=body.password,
        )
    except DomainError as e:
        access_log.register(
            access_log.SERVICE_ACCOUNT_CREATED,
            request=request,
            user=current_user,
            success=False,
            detail={"alcances": body.scopes, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.SERVICE_ACCOUNT_CREATED,
        request=request,
        user=current_user,
        resource=f"cuenta_servicio:{account['id']}",
        detail={
            "cuenta_servicio_id": account["id"],
            "nombre": account["name"],
            "alcances": account["scopes"],
            "vence_en": account["expires_at"],
        },
    )
    return account


@router.post("/{account_id}/revocation", response_model=None, summary="Revocar cuenta de servicio")
def revoke(
    account_id: int,
    body: RevocationIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ADMIN_ONLY)),
) -> dict[str, Any]:
    """Revoca la cuenta: su clave deja de servir de inmediato y no se puede reactivar."""
    resource = f"cuenta_servicio:{account_id}"
    try:
        account = service.revoke(db, account_id, current_user["id"], reason=body.reason, password=body.password)
    except DomainError as e:
        access_log.register(
            access_log.SERVICE_ACCOUNT_REVOKED,
            request=request,
            user=current_user,
            success=False,
            resource=resource,
            detail={"cuenta_servicio_id": account_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.SERVICE_ACCOUNT_REVOKED,
        request=request,
        user=current_user,
        resource=resource,
        detail={"cuenta_servicio_id": account_id, "motivo": account["revocation_reason"]},
    )
    return account
