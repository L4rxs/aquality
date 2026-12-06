# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Gestión de usuarios desde la plataforma (F27b). Solo ``admin``.

GET   /usuarios                       usuarios con su rol y su perfil profesional
POST  /usuarios                       crea un usuario con rol y contraseña inicial (la cambia al entrar)
POST  /usuarios/{id}/activacion       desactiva o reactiva (nunca la propia cuenta)
POST  /usuarios/{id}/password         contraseña temporal (la cambia en su próximo ingreso)

Todo queda en la bitácora con identificadores, sin contraseñas.
"""

from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.errores import ErrorDeDominio
from api.core.security import require_role
from api.deps import get_db
from api.services import usuarios as servicio

router = APIRouter(prefix="/usuarios", tags=["Usuarios"])

SOLO_ADMIN = ["admin"]


class UsuarioIn(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=255)
    nombre_completo: str | None = Field(None, max_length=255)
    rol: Literal["admin", "gerencia", "ingeniero", "operador"]
    password: str = Field(..., min_length=1, max_length=100)


class ActivacionIn(BaseModel):
    activo: bool


class PasswordIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=100)


@router.get("", response_model=None)
def listar(db: Session = Depends(get_db), current_user: dict = Depends(require_role(SOLO_ADMIN))) -> dict[str, Any]:
    """Usuarios de la instalación, los activos primero, con los roles disponibles."""
    return servicio.listar(db)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=None)
def crear(
    body: UsuarioIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SOLO_ADMIN)),
) -> dict[str, Any]:
    """Crea un usuario activo; debe cambiar la contraseña inicial en su primer ingreso."""
    try:
        u = servicio.crear(
            db,
            current_user["id"],
            username=body.username,
            email=body.email,
            nombre_completo=body.nombre_completo,
            rol=body.rol,
            password=body.password,
        )
    except ErrorDeDominio as e:
        bitacora.registrar(
            bitacora.USUARIO_CREADO,
            request=request,
            usuario=current_user,
            exito=False,
            detalle={"rol": body.rol, "estado_http": e.status, "motivo": e.detalle},
        )
        raise
    bitacora.registrar(
        bitacora.USUARIO_CREADO,
        request=request,
        usuario=current_user,
        recurso=f"usuario:{u['id']}",
        detalle={"usuario_id": u["id"], "rol": u["rol"]},
    )
    return u


@router.post("/{usuario_id}/activacion", response_model=None)
def activacion(
    usuario_id: int,
    body: ActivacionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SOLO_ADMIN)),
) -> dict[str, Any]:
    """Desactiva (cierra sus sesiones; no borra nada) o reactiva un usuario."""
    accion = bitacora.USUARIO_REACTIVADO if body.activo else bitacora.USUARIO_DESACTIVADO
    try:
        u = servicio.cambiar_activo(db, usuario_id, current_user["id"], body.activo)
    except ErrorDeDominio as e:
        bitacora.registrar(
            accion,
            request=request,
            usuario=current_user,
            exito=False,
            recurso=f"usuario:{usuario_id}",
            detalle={"usuario_id": usuario_id, "estado_http": e.status, "motivo": e.detalle},
        )
        raise
    bitacora.registrar(
        accion,
        request=request,
        usuario=current_user,
        recurso=f"usuario:{usuario_id}",
        detalle={"usuario_id": usuario_id, "sesiones_revocadas": u["sesiones_revocadas"]},
    )
    return u


@router.post("/{usuario_id}/password", response_model=None)
def restablecer_password(
    usuario_id: int,
    body: PasswordIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(SOLO_ADMIN)),
) -> dict[str, Any]:
    """Contraseña temporal para otro usuario; sus sesiones se cierran y la cambia al entrar."""
    u = servicio.restablecer_password(db, usuario_id, current_user["id"], body.password)
    bitacora.registrar(
        bitacora.USUARIO_PASSWORD_RESTABLECIDA,
        request=request,
        usuario=current_user,
        recurso=f"usuario:{usuario_id}",
        detalle={"usuario_id": usuario_id},
    )
    return u
