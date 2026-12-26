# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Authentication: login and logout, renewal, profile, password and lockouts (F10a).

It used to live in the auth router. Here are the rules of F2 and F6:

- attempt limit in Redis by IP and by user (429 with ``Retry-After``);
- a successful login clears the user's counter and takes one off the IP's;
- the refresh token rotates and, if reused, the whole session is revoked;
- changing the password revokes the user's other sessions;
- everything is recorded in ``access_logs``.

The httpOnly cookies are HTTP matters and the router sets them.
"""

from __future__ import annotations

from typing import Any

import jwt
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request

from api.core import access_log, sessions
from api.core.errors import DomainError
from api.core.security import (
    ALGORITHM,
    SECRET_KEY,
    accounts_only_in,
    authenticate_user,
    hash_password,
    issue_tokens,
    single_organization_install,
    verify_password,
)


def _blocked(seconds: int) -> DomainError:
    minutes = max(1, -(-seconds // 60))
    return DomainError(
        429,
        "Demasiados intentos fallidos. Por seguridad, el ingreso quedó bloqueado "
        f"temporalmente. Intenta de nuevo en {minutes} min.",
        headers={"Retry-After": str(seconds)},
    )


def log_in(db: Session, request: Request, username: str, password: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Checks the lockout and the credentials and opens a session; returns (user, tokens).

    - 429 if the IP or the user is locked out, even if the password is right;
    - 401 if the credentials are not valid (and the failure counts for the lockout).
    """
    ip = access_log.ip_of(request) or "desconocida"
    user_text = (username or "").strip()

    lockout = sessions.login_lockout(ip, user_text)
    if lockout:
        access_log.register(access_log.LOGIN_LOCKED, request=request, username=user_text, success=False)
        raise _blocked(lockout)

    user = authenticate_user(user_text, password)
    if not user:
        lockout = sessions.record_login_failure(ip, user_text)
        access_log.register(access_log.LOGIN_FAILED, request=request, username=user_text, success=False)
        if lockout:
            raise _blocked(lockout)
        raise DomainError(401, "Credenciales incorrectas", headers={"WWW-Authenticate": "Bearer"})

    sessions.clear_user_failures(user_text)
    # F6: a successful login also takes one failure off its IP (shared NAT)
    sessions.discount_ip_failure(ip)
    tokens = issue_tokens(user)
    db.execute(text("UPDATE users SET last_login = NOW() WHERE id = :uid"), {"uid": user["id"]})
    db.commit()
    access_log.register(access_log.LOGIN_OK, request=request, user=user)
    return user, tokens


def renew(db: Session, request: Request, refresh: str | None) -> dict[str, Any]:
    """Rotates the refresh token and issues new tokens of the same session.

    401 if there is no refresh token, it expired, the session was revoked or the token had
    already been used (then the session is revoked: someone copied the cookie).
    """
    if not refresh:
        raise DomainError(401, "Sin sesión para renovar")
    try:
        payload = jwt.decode(refresh, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise DomainError(401, "Sesión vencida. Inicia sesión de nuevo.") from exc
    if payload.get("typ") != "refresh" or not payload.get("sid") or not payload.get("jti"):
        raise DomainError(401, "Sesión no válida")

    sid = payload["sid"]
    result, new_jti = sessions.rotate_refresh(sid, payload["jti"])
    if result == -1:
        access_log.register(
            access_log.REFRESH_REUSED,
            request=request,
            username=payload.get("sub"),
            success=False,
            detail={"sesion_revocada": True},
        )
    if result != 1:
        raise DomainError(401, "Sesión cerrada o vencida. Inicia sesión de nuevo.")

    row = db.execute(
        text("""
            SELECT u.id, u.username, u.email, u.role_id AS rol_id, u.is_active AND o.is_active AS activo
            FROM users u
            JOIN organizations o ON o.id = u.organization_id
            WHERE u.id = :uid
        """),
        {"uid": payload.get("user_id")},
    ).fetchone()
    # S0 (P2-02): deactivating the organization also stops the renewal of its sessions
    if not row or not row.activo or row.username != payload.get("sub"):
        sessions.revoke_session(sid)
        raise DomainError(401, "Usuario inactivo o no existe")
    user = {"id": row.id, "username": row.username, "email": row.email, "rol_id": row.rol_id}
    return issue_tokens(user, sid=sid, jti=new_jti)


def log_out(request: Request, access: str | None, refresh: str | None) -> None:
    """Revokes the access token's session or, if it already expired, the refresh token's; 401 if there is none."""
    sid = None
    username = None
    for raw, kind in ((access, "access"), (refresh, "refresh")):
        if not raw:
            continue
        try:
            payload = jwt.decode(raw, SECRET_KEY, algorithms=[ALGORITHM])
        except jwt.PyJWTError:
            continue
        if payload.get("typ", "access") == kind and payload.get("sid"):
            sid, username = payload["sid"], payload.get("sub")
            break
    if not sid:
        raise DomainError(401, "No hay sesión activa")
    sessions.revoke_session(sid)
    access_log.register(access_log.LOGOUT, request=request, username=username)


def profile(db: Session, user_id: int) -> dict[str, Any]:
    """The user's data with the name of their role (without the password hash)."""
    row = db.execute(
        text("""
        SELECT u.id, u.username, u.email, u.full_name AS nombre_completo,
               u.role_id AS rol_id, u.last_login AS ultimo_login, r.name as rol_nombre,
               u.must_change_password AS debe_cambiar_password,
               u.organization_id AS organizacion_id, o.name AS organizacion_nombre
        FROM users u
        LEFT JOIN roles r ON u.role_id = r.id
        LEFT JOIN organizations o ON o.id = u.organization_id
        WHERE u.id = :uid
    """),
        {"uid": user_id},
    ).fetchone()
    if not row:
        raise DomainError(404, "Usuario no encontrado (inconsistencia token-BD)")
    return {
        "id": row.id,
        "username": row.username,
        "email": row.email,
        "nombre_completo": row.nombre_completo,
        "rol_id": row.rol_id,
        "organizacion_id": row.organizacion_id,
        "organizacion_nombre": row.organizacion_nombre,
        "rol_nombre": row.rol_nombre or "desconocido",
        "ultimo_login": row.ultimo_login,
        "debe_cambiar_password": bool(row.debe_cambiar_password),
    }


def change_password(db: Session, request: Request, user: dict[str, Any], current: str, new_item: str) -> dict[str, Any]:
    """Changes the password and revokes the other sessions (the current one stays open); 400 if the current one does not
    match.
    """
    row = db.execute(text("SELECT hashed_password FROM users WHERE id = :uid"), {"uid": user["id"]}).fetchone()
    if not row or not verify_password(current, row.hashed_password):
        raise DomainError(400, "Password actual incorrecta")
    if verify_password(new_item, row.hashed_password):
        raise DomainError(400, "La contraseña nueva debe ser distinta de la actual")
    db.execute(
        text("UPDATE users SET hashed_password = :hash, must_change_password = FALSE WHERE id = :uid"),
        {"hash": hash_password(new_item), "uid": user["id"]},
    )
    db.commit()
    revoked = sessions.revoke_user_sessions(user["id"], except_id=user.get("sid"))
    access_log.register(access_log.PASSWORD_CHANGED, request=request, user=user, detail={"sesiones_revocadas": revoked})
    return {
        "mensaje": "Password actualizada exitosamente",
        "usuario_id": user["id"],
        "sesiones_revocadas": revoked,
    }


def lockouts(user: dict[str, Any]) -> dict[str, Any]:
    """
    Current failed attempt counters that the admin ``user`` may see.

    The counters live in Redis and belong to the whole installation. With several
    organizations, an admin only sees those of their own accounts; those of IPs and of
    non-existent users cannot be attributed to an organization and are hidden (``ip_visibles``
    is False). S0, P0-02.
    """
    counters = sessions.login_counters()
    only_one = single_organization_install()
    if not only_one:
        own_items = accounts_only_in([c["valor"] for c in counters if c["tipo"] == "usuario"], user["organizacion_id"])
        counters = [c for c in counters if c["tipo"] == "usuario" and c["valor"] in own_items]
    return {
        "maximo_fallos": sessions.LOGIN_MAX_FAILURES,
        "bloqueo_minutos": sessions.LOGIN_LOCKOUT_SECONDS // 60,
        "ip_visibles": only_one,
        "contadores": counters,
    }


def unlock(request: Request, user: dict[str, Any], kind: str, value: str) -> dict[str, Any]:
    """
    Deletes the counter of an IP or a user and records it; 404 if there was no counter.

    With several organizations: 403 for an IP (it is shared; the lockout runs out by itself)
    and the same 404 for someone else's account as for one without a counter, so its existence
    is not revealed.
    """
    value = value.strip()
    if kind == "usuario":
        value = value.lower()
    if not single_organization_install():
        if kind == "ip":
            raise DomainError(
                403,
                "Los bloqueos por IP son comunes a todas las organizaciones de la instalación: "
                f"vencen solos en {sessions.LOGIN_LOCKOUT_SECONDS // 60} min.",
            )
        if value not in accounts_only_in([value], user["organizacion_id"]):
            raise DomainError(404, f"No hay intentos fallidos registrados para {kind} '{value}'")
    previous_items = sessions.unlock_login(kind, value)
    if previous_items is None:
        raise DomainError(404, f"No hay intentos fallidos registrados para {kind} '{value}'")
    access_log.register(
        access_log.LOGIN_UNLOCKED,
        request=request,
        user=user,
        resource=f"{kind}:{value}",
        detail={
            "tipo": kind,
            "valor": value,
            "fallos_previos": previous_items,
            "estaba_bloqueado": previous_items >= sessions.LOGIN_MAX_FAILURES,
        },
    )
    return {"tipo": kind, "valor": value, "fallos_previos": previous_items, "desbloqueado": True}


def accesses(db: Session, limit: int, action: str | None, user_id: int | None) -> dict[str, Any]:
    """Log of accesses and sensitive actions, most recent first."""
    rows = (
        db.execute(
            text("""
        SELECT id, logged_at AS fecha, user_id AS usuario_id, username, ip, action AS accion, succeeded AS exito,
               resource AS recurso, detail AS detalle
        FROM access_logs
        WHERE (CAST(:accion AS TEXT) IS NULL OR action = :accion)
          AND (CAST(:uid AS INTEGER) IS NULL OR user_id = :uid)
        ORDER BY logged_at DESC, id DESC
        LIMIT :lim
    """),
            {"accion": action, "uid": user_id, "lim": limit},
        )
        .mappings()
        .all()
    )
    return {"datos": [dict(r) for r in rows], "total": len(rows)}
