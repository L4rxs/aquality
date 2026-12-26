# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""User management from the platform (F27b: D-F11-11 and D-F11-13).

- An ``admin`` creates users with their role and an initial password; the user changes it on
  their first login (``must_change_password``): meanwhile the API only lets them see their
  profile, change the password and log out.
- Deactivating deletes nothing: the signed documents, the endorsements and the access log are
  kept; the open sessions are closed at once. Nobody deactivates themselves, and there is
  always at least one active ``admin``.
- The access log stores identifiers, never passwords.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core import sessions
from api.core.errors import DomainError
from api.core.security import ALL_ROLES, hash_password

logger = logging.getLogger(__name__)

_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,49}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 10

_SQL_USERS = """
    SELECT u.id, u.username, u.email, u.full_name AS nombre_completo, u.is_active AS activo,
           u.last_login AS ultimo_login, u.created_at,
           u.must_change_password AS debe_cambiar_password, u.deactivated_at AS desactivado_en, r.name AS rol,
           p.id AS perfil_id, p.status AS perfil_estado, p.is_active AS perfil_activo
    FROM users u
    JOIN roles r ON r.id = u.role_id
    LEFT JOIN professional_profiles p ON p.user_id = u.id
"""


def _public_url(r: Any) -> dict[str, Any]:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in dict(r).items()}


def list_items(db: Session) -> dict[str, Any]:
    """Every user with their role and professional profile (if any); active ones first."""
    rows = db.execute(text(_SQL_USERS + " ORDER BY u.is_active DESC, u.username")).mappings().all()
    return {"usuarios": [_public_url(f) for f in rows], "roles": ALL_ROLES, "min_password": MIN_PASSWORD}


def get(db: Session, user_id: int) -> dict[str, Any]:
    row = db.execute(text(_SQL_USERS + " WHERE u.id = :i"), {"i": user_id}).mappings().first()
    if not row:
        raise DomainError(404, "Usuario no encontrado")
    return _public_url(row)


def _validate_password(password: str, username: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise DomainError(422, f"La contraseña inicial debe tener al menos {MIN_PASSWORD} caracteres")
    if username.lower() in password.lower():
        raise DomainError(422, "La contraseña no puede contener el nombre de usuario")


def create(
    db: Session,
    admin_id: int,
    *,
    username: str,
    email: str,
    full_name: str | None,
    role: str,
    password: str,
) -> dict[str, Any]:
    """Creates an active user who must change the password on their first login. 409 if the user or the
    email already exists.
    """
    username = username.strip().lower()
    email = email.strip().lower()
    if not _USERNAME.match(username):
        raise DomainError(
            422, "Usuario inválido: de 3 a 50 caracteres en minúscula, números, punto, guion o guion bajo"
        )
    if not _EMAIL.match(email):
        raise DomainError(422, "Correo electrónico inválido")
    if role not in ALL_ROLES:
        raise DomainError(422, f"Rol inválido; use uno de: {', '.join(ALL_ROLES)}")
    _validate_password(password, username)
    role_id = db.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": role}).scalar()
    if role_id is None:
        raise DomainError(422, f"El rol {role} no existe en esta instalación")
    try:
        uid = db.execute(
            text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active,
                                      must_change_password, created_by)
                VALUES (:r, :u, :e, :n, :h, TRUE, TRUE, :a)
                RETURNING id
            """),
            {
                "r": role_id,
                "u": username,
                "e": email,
                "n": (full_name or "").strip() or None,
                "h": hash_password(password),
                "a": admin_id,
            },
        ).scalar_one()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DomainError(409, "Ya existe un usuario con ese nombre de usuario o correo") from exc
    logger.info("Usuario %s creado por el admin %s (rol %s)", uid, admin_id, role)
    return get(db, uid)


def _active_admins(db: Session) -> int:
    return int(
        db.execute(
            text("SELECT count(*) FROM users u JOIN roles r ON r.id = u.role_id WHERE r.name = 'admin' AND u.is_active")
        ).scalar()
        or 0
    )


def set_active(db: Session, user_id: int, admin_id: int, is_active: bool) -> dict[str, Any]:
    """Deactivates or reactivates a user. Inactive: they cannot log in and their sessions are closed; nothing is deleted.

    403 if they deactivate themselves; 409 if they were already in that status or if no active admin would remain.
    """
    u = get(db, user_id)
    if user_id == admin_id and not is_active:
        raise DomainError(403, "Nadie puede desactivar su propia cuenta")
    if bool(u["activo"]) == is_active:
        raise DomainError(409, f"El usuario ya está {'activo' if is_active else 'desactivado'}")
    if not is_active and u["rol"] == "admin" and _active_admins(db) <= 1:
        raise DomainError(409, "No se puede desactivar el único administrador activo")
    db.execute(
        text("""
            UPDATE users SET is_active = :act,
                   deactivated_at = CASE WHEN :act THEN NULL ELSE NOW() END,
                   deactivated_by = CASE WHEN :act THEN NULL ELSE CAST(:a AS INTEGER) END
            WHERE id = :i
        """),
        {"act": is_active, "a": admin_id, "i": user_id},
    )
    db.commit()
    revoked = 0 if is_active else sessions.revoke_user_sessions(user_id)
    logger.info("Usuario %s %s por el admin %s", user_id, "reactivado" if is_active else "desactivado", admin_id)
    return {**get(db, user_id), "sesiones_revocadas": revoked}


def reset_password(db: Session, user_id: int, admin_id: int, password: str) -> dict[str, Any]:
    """An admin sets a temporary password for another user, who changes it on their next login."""
    u = get(db, user_id)
    if user_id == admin_id:
        raise DomainError(403, "Use «Cambiar contraseña» para la suya")
    _validate_password(password, u["username"])
    db.execute(
        text("UPDATE users SET hashed_password = :h, must_change_password = TRUE WHERE id = :i"),
        {"h": hash_password(password), "i": user_id},
    )
    db.commit()
    revoked = sessions.revoke_user_sessions(user_id)
    return {**get(db, user_id), "sesiones_revocadas": revoked}
