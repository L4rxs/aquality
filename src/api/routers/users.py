# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
User management from the platform (F27b). ``admin`` only.

GET   /usuarios                       users with their role and their professional profile
POST  /usuarios                       creates a user with a role and an initial password (changed on entry)
POST  /usuarios/{id}/activacion       deactivates or reactivates (never one's own account)
POST  /usuarios/{id}/password         temporary password (changed on their next sign-in)

Everything is recorded in the log with identifiers, without passwords.
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.core import access_log
from api.core.errors import DomainError
from api.core.security import require_role
from api.deps import get_db
from api.services import users as service

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])

ADMIN_ONLY = ["admin"]


class UserIn(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=255)
    nombre_completo: str | None = Field(None, max_length=255)
    rol: Literal["admin", "gerencia", "ingeniero", "operador"]
    password: str = Field(..., min_length=1, max_length=100)


class ActivationIn(BaseModel):
    activo: bool


class PasswordIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=100)


@router.get("", response_model=None, summary="Listar")
def list_items(db: Session = Depends(get_db), current_user: dict = Depends(require_role(ADMIN_ONLY))) -> dict[str, Any]:
    """Usuarios de la instalación, los activos primero, con los roles disponibles."""
    return service.list_items(db)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=None, summary="Crear")
def create(
    body: UserIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ADMIN_ONLY)),
) -> dict[str, Any]:
    """Crea un usuario activo; debe cambiar la contraseña inicial en su primer ingreso."""
    try:
        u = service.create(
            db,
            current_user["id"],
            username=body.username,
            email=body.email,
            full_name=body.nombre_completo,
            role=body.rol,
            password=body.password,
        )
    except DomainError as e:
        access_log.register(
            access_log.USER_CREATED,
            request=request,
            user=current_user,
            success=False,
            detail={"rol": body.rol, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.USER_CREATED,
        request=request,
        user=current_user,
        resource=f"usuario:{u['id']}",
        detail={"usuario_id": u["id"], "rol": u["rol"]},
    )
    return u


@router.post("/{usuario_id}/activacion", response_model=None, summary="Activacion")
def activation(
    usuario_id: int,
    body: ActivationIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ADMIN_ONLY)),
) -> dict[str, Any]:
    """Desactiva (cierra sus sesiones; no borra nada) o reactiva un usuario."""
    action = access_log.USER_REACTIVATED if body.activo else access_log.USER_DEACTIVATED
    try:
        u = service.set_active(db, usuario_id, current_user["id"], body.activo)
    except DomainError as e:
        access_log.register(
            action,
            request=request,
            user=current_user,
            success=False,
            resource=f"usuario:{usuario_id}",
            detail={"usuario_id": usuario_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        action,
        request=request,
        user=current_user,
        resource=f"usuario:{usuario_id}",
        detail={"usuario_id": usuario_id, "sesiones_revocadas": u["sesiones_revocadas"]},
    )
    return u


@router.post("/{usuario_id}/password", response_model=None, summary="Restablecer Password")
def reset_password(
    usuario_id: int,
    body: PasswordIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ADMIN_ONLY)),
) -> dict[str, Any]:
    """Contraseña temporal para otro usuario; sus sesiones se cierran y la cambia al entrar."""
    u = service.reset_password(db, usuario_id, current_user["id"], body.password)
    access_log.register(
        access_log.USER_PASSWORD_RESET,
        request=request,
        user=current_user,
        resource=f"usuario:{usuario_id}",
        detail={"usuario_id": usuario_id},
    )
    return u
