# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Gestión de usuarios desde la plataforma (F27b: D-F11-11 y D-F11-13).

- Un ``admin`` crea usuarios con su rol y una contraseña inicial; el usuario la
  cambia en su primer ingreso (``debe_cambiar_password``): mientras tanto la API
  solo le deja ver su perfil, cambiar la contraseña y cerrar la sesión.
- Desactivar no borra nada: los documentos firmados, los avales y la bitácora se
  conservan; las sesiones abiertas se cierran al instante. Nadie se desactiva a
  sí mismo, y siempre queda al menos un ``admin`` activo.
- La bitácora guarda identificadores, nunca contraseñas.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core import sesiones
from api.core.errores import ErrorDeDominio
from api.core.security import TODOS_LOS_ROLES, hash_password

logger = logging.getLogger(__name__)

_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,49}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 10

_SQL_USUARIOS = """
    SELECT u.id, u.username, u.email, u.full_name AS nombre_completo, u.is_active AS activo,
           u.last_login AS ultimo_login, u.created_at,
           u.must_change_password AS debe_cambiar_password, u.deactivated_at AS desactivado_en, r.name AS rol,
           p.id AS perfil_id, p.status AS perfil_estado, p.is_active AS perfil_activo
    FROM users u
    JOIN roles r ON r.id = u.role_id
    LEFT JOIN professional_profiles p ON p.user_id = u.id
"""


def _publico(r: Any) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in dict(r).items()}


def listar(db: Session) -> dict[str, Any]:
    """Todos los usuarios con su rol y su perfil profesional (si lo tienen); los activos primero."""
    filas = db.execute(text(_SQL_USUARIOS + " ORDER BY u.is_active DESC, u.username")).mappings().all()
    return {"usuarios": [_publico(f) for f in filas], "roles": TODOS_LOS_ROLES, "min_password": MIN_PASSWORD}


def obtener(db: Session, usuario_id: int) -> dict[str, Any]:
    fila = db.execute(text(_SQL_USUARIOS + " WHERE u.id = :i"), {"i": usuario_id}).mappings().first()
    if not fila:
        raise ErrorDeDominio(404, "Usuario no encontrado")
    return _publico(fila)


def _validar_password(password: str, username: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise ErrorDeDominio(422, f"La contraseña inicial debe tener al menos {MIN_PASSWORD} caracteres")
    if username.lower() in password.lower():
        raise ErrorDeDominio(422, "La contraseña no puede contener el nombre de usuario")


def crear(
    db: Session,
    admin_id: int,
    *,
    username: str,
    email: str,
    nombre_completo: str | None,
    rol: str,
    password: str,
) -> dict[str, Any]:
    """Crea un usuario activo que debe cambiar la contraseña en su primer ingreso. 409 si el usuario o el
    correo ya existen."""
    username = username.strip().lower()
    email = email.strip().lower()
    if not _USERNAME.match(username):
        raise ErrorDeDominio(
            422, "Usuario inválido: de 3 a 50 caracteres en minúscula, números, punto, guion o guion bajo"
        )
    if not _EMAIL.match(email):
        raise ErrorDeDominio(422, "Correo electrónico inválido")
    if rol not in TODOS_LOS_ROLES:
        raise ErrorDeDominio(422, f"Rol inválido; use uno de: {', '.join(TODOS_LOS_ROLES)}")
    _validar_password(password, username)
    rol_id = db.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": rol}).scalar()
    if rol_id is None:
        raise ErrorDeDominio(422, f"El rol {rol} no existe en esta instalación")
    try:
        uid = db.execute(
            text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active,
                                      must_change_password, created_by)
                VALUES (:r, :u, :e, :n, :h, TRUE, TRUE, :a)
                RETURNING id
            """),
            {
                "r": rol_id,
                "u": username,
                "e": email,
                "n": (nombre_completo or "").strip() or None,
                "h": hash_password(password),
                "a": admin_id,
            },
        ).scalar_one()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ErrorDeDominio(409, "Ya existe un usuario con ese nombre de usuario o correo") from exc
    logger.info("Usuario %s creado por el admin %s (rol %s)", uid, admin_id, rol)
    return obtener(db, uid)


def _admins_activos(db: Session) -> int:
    return int(
        db.execute(
            text("SELECT count(*) FROM users u JOIN roles r ON r.id = u.role_id WHERE r.name = 'admin' AND u.is_active")
        ).scalar()
        or 0
    )


def cambiar_activo(db: Session, usuario_id: int, admin_id: int, activo: bool) -> dict[str, Any]:
    """Desactiva o reactiva un usuario. Desactivado: no entra y sus sesiones se cierran; nada se borra.

    403 si se desactiva a sí mismo; 409 si ya estaba en ese estado o si quedaría sin ningún admin activo.
    """
    u = obtener(db, usuario_id)
    if usuario_id == admin_id and not activo:
        raise ErrorDeDominio(403, "Nadie puede desactivar su propia cuenta")
    if bool(u["activo"]) == activo:
        raise ErrorDeDominio(409, f"El usuario ya está {'activo' if activo else 'desactivado'}")
    if not activo and u["rol"] == "admin" and _admins_activos(db) <= 1:
        raise ErrorDeDominio(409, "No se puede desactivar el único administrador activo")
    db.execute(
        text("""
            UPDATE users SET is_active = :act,
                   deactivated_at = CASE WHEN :act THEN NULL ELSE NOW() END,
                   deactivated_by = CASE WHEN :act THEN NULL ELSE CAST(:a AS INTEGER) END
            WHERE id = :i
        """),
        {"act": activo, "a": admin_id, "i": usuario_id},
    )
    db.commit()
    revocadas = 0 if activo else sesiones.revocar_sesiones_usuario(usuario_id)
    logger.info("Usuario %s %s por el admin %s", usuario_id, "reactivado" if activo else "desactivado", admin_id)
    return {**obtener(db, usuario_id), "sesiones_revocadas": revocadas}


def restablecer_password(db: Session, usuario_id: int, admin_id: int, password: str) -> dict[str, Any]:
    """Un admin pone una contraseña temporal a otro usuario; la cambia en su próximo ingreso."""
    u = obtener(db, usuario_id)
    if usuario_id == admin_id:
        raise ErrorDeDominio(403, "Use «Cambiar contraseña» para la suya")
    _validar_password(password, u["username"])
    db.execute(
        text("UPDATE users SET hashed_password = :h, must_change_password = TRUE WHERE id = :i"),
        {"h": hash_password(password), "i": usuario_id},
    )
    db.commit()
    revocadas = sesiones.revocar_sesiones_usuario(usuario_id)
    return {**obtener(db, usuario_id), "sesiones_revocadas": revocadas}
