# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Autenticación: inicio y cierre de sesión, renovación, perfil, contraseña y bloqueos (F10a).

Antes vivía en ``api/routers/auth.py``. Aquí quedan las reglas de F2 y F6:

- límite de intentos en Redis por IP y por usuario (429 con ``Retry-After``);
- un login correcto limpia el contador del usuario y descuenta uno de la IP;
- el *refresh* rota y, si se reutiliza, la sesión completa se revoca;
- cambiar la contraseña revoca las demás sesiones del usuario;
- todo queda en ``access_logs``.

Las cookies httpOnly son de HTTP y las fija el router.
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


def _bloqueado(segundos: int) -> DomainError:
    minutos = max(1, -(-segundos // 60))
    return DomainError(
        429,
        "Demasiados intentos fallidos. Por seguridad, el ingreso quedó bloqueado "
        f"temporalmente. Intenta de nuevo en {minutos} min.",
        headers={"Retry-After": str(segundos)},
    )


def iniciar_sesion(
    db: Session, request: Request, username: str, password: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Comprueba el bloqueo y las credenciales y abre una sesión; devuelve (usuario, tokens).

    - 429 si la IP o el usuario están bloqueados, aunque la contraseña sea correcta;
    - 401 si las credenciales no sirven (y el fallo cuenta para el bloqueo).
    """
    ip = access_log.ip_of(request) or "desconocida"
    usuario_txt = (username or "").strip()

    bloqueo = sessions.login_lockout(ip, usuario_txt)
    if bloqueo:
        access_log.register(access_log.LOGIN_LOCKED, request=request, username=usuario_txt, success=False)
        raise _bloqueado(bloqueo)

    usuario = authenticate_user(usuario_txt, password)
    if not usuario:
        bloqueo = sessions.record_login_failure(ip, usuario_txt)
        access_log.register(access_log.LOGIN_FAILED, request=request, username=usuario_txt, success=False)
        if bloqueo:
            raise _bloqueado(bloqueo)
        raise DomainError(401, "Credenciales incorrectas", headers={"WWW-Authenticate": "Bearer"})

    sessions.clear_user_failures(usuario_txt)
    # F6: un login correcto también descuenta un fallo de su IP (NAT compartido)
    sessions.discount_ip_failure(ip)
    tokens = issue_tokens(usuario)
    db.execute(text("UPDATE users SET last_login = NOW() WHERE id = :uid"), {"uid": usuario["id"]})
    db.commit()
    access_log.register(access_log.LOGIN_OK, request=request, user=usuario)
    return usuario, tokens


def renovar(db: Session, request: Request, refresh: str | None) -> dict[str, Any]:
    """Rota el *refresh* y emite tokens nuevos de la misma sesión.

    401 si no hay *refresh*, venció, la sesión fue revocada o el *refresh* ya
    se había usado (en ese caso se revoca la sesión: alguien copió la cookie).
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
    resultado, nuevo_jti = sessions.rotate_refresh(sid, payload["jti"])
    if resultado == -1:
        access_log.register(
            access_log.REFRESH_REUSED,
            request=request,
            username=payload.get("sub"),
            success=False,
            detail={"sesion_revocada": True},
        )
    if resultado != 1:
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
    # S0 (P2-02): desactivar la organización también corta la renovación de sus sesiones
    if not row or not row.activo or row.username != payload.get("sub"):
        sessions.revoke_session(sid)
        raise DomainError(401, "Usuario inactivo o no existe")
    usuario = {"id": row.id, "username": row.username, "email": row.email, "rol_id": row.rol_id}
    return issue_tokens(usuario, sid=sid, jti=nuevo_jti)


def cerrar_sesion(request: Request, acceso: str | None, refresh: str | None) -> None:
    """Revoca la sesión del token de acceso o, si ya venció, la del *refresh*; 401 si no hay ninguna."""
    sid = None
    username = None
    for crudo, tipo in ((acceso, "access"), (refresh, "refresh")):
        if not crudo:
            continue
        try:
            payload = jwt.decode(crudo, SECRET_KEY, algorithms=[ALGORITHM])
        except jwt.PyJWTError:
            continue
        if payload.get("typ", "access") == tipo and payload.get("sid"):
            sid, username = payload["sid"], payload.get("sub")
            break
    if not sid:
        raise DomainError(401, "No hay sesión activa")
    sessions.revoke_session(sid)
    access_log.register(access_log.LOGOUT, request=request, username=username)


def perfil(db: Session, usuario_id: int) -> dict[str, Any]:
    """Datos del usuario con el nombre de su rol (sin el hash de la contraseña)."""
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
        {"uid": usuario_id},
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


def cambiar_password(db: Session, request: Request, usuario: dict[str, Any], actual: str, nueva: str) -> dict[str, Any]:
    """Cambia la contraseña y revoca las demás sesiones (la actual sigue abierta); 400 si la actual no coincide."""
    row = db.execute(text("SELECT hashed_password FROM users WHERE id = :uid"), {"uid": usuario["id"]}).fetchone()
    if not row or not verify_password(actual, row.hashed_password):
        raise DomainError(400, "Password actual incorrecta")
    if verify_password(nueva, row.hashed_password):
        raise DomainError(400, "La contraseña nueva debe ser distinta de la actual")
    db.execute(
        text("UPDATE users SET hashed_password = :hash, must_change_password = FALSE WHERE id = :uid"),
        {"hash": hash_password(nueva), "uid": usuario["id"]},
    )
    db.commit()
    revocadas = sessions.revoke_user_sessions(usuario["id"], except_id=usuario.get("sid"))
    access_log.register(
        access_log.PASSWORD_CHANGED, request=request, user=usuario, detail={"sesiones_revocadas": revocadas}
    )
    return {
        "mensaje": "Password actualizada exitosamente",
        "usuario_id": usuario["id"],
        "sesiones_revocadas": revocadas,
    }


def bloqueos(usuario: dict[str, Any]) -> dict[str, Any]:
    """
    Contadores de intentos fallidos vigentes que puede ver el admin ``usuario``.

    Los contadores viven en Redis y son de toda la instalación. Con varias organizaciones, un
    admin solo ve los de las cuentas de la suya; los de IP y los de usuarios inexistentes no se
    pueden atribuir a una organización y se ocultan (``ip_visibles`` es False). S0, P0-02.
    """
    contadores = sessions.login_counters()
    unica = single_organization_install()
    if not unica:
        propias = accounts_only_in(
            [c["valor"] for c in contadores if c["tipo"] == "usuario"], usuario["organizacion_id"]
        )
        contadores = [c for c in contadores if c["tipo"] == "usuario" and c["valor"] in propias]
    return {
        "maximo_fallos": sessions.LOGIN_MAX_FAILURES,
        "bloqueo_minutos": sessions.LOGIN_LOCKOUT_SECONDS // 60,
        "ip_visibles": unica,
        "contadores": contadores,
    }


def desbloquear(request: Request, usuario: dict[str, Any], tipo: str, valor: str) -> dict[str, Any]:
    """
    Borra el contador de una IP o de un usuario y lo registra; 404 si no había contador.

    Con varias organizaciones: 403 para una IP (es compartida; el bloqueo vence solo) y el mismo
    404 para una cuenta ajena que para una sin contador, para no revelar que existe.
    """
    valor = valor.strip()
    if tipo == "usuario":
        valor = valor.lower()
    if not single_organization_install():
        if tipo == "ip":
            raise DomainError(
                403,
                "Los bloqueos por IP son comunes a todas las organizaciones de la instalación: "
                f"vencen solos en {sessions.LOGIN_LOCKOUT_SECONDS // 60} min.",
            )
        if valor not in accounts_only_in([valor], usuario["organizacion_id"]):
            raise DomainError(404, f"No hay intentos fallidos registrados para {tipo} '{valor}'")
    previos = sessions.unlock_login(tipo, valor)
    if previos is None:
        raise DomainError(404, f"No hay intentos fallidos registrados para {tipo} '{valor}'")
    access_log.register(
        access_log.LOGIN_UNLOCKED,
        request=request,
        user=usuario,
        resource=f"{tipo}:{valor}",
        detail={
            "tipo": tipo,
            "valor": valor,
            "fallos_previos": previos,
            "estaba_bloqueado": previos >= sessions.LOGIN_MAX_FAILURES,
        },
    )
    return {"tipo": tipo, "valor": valor, "fallos_previos": previos, "desbloqueado": True}


def accesos(db: Session, limite: int, accion: str | None, usuario_id: int | None) -> dict[str, Any]:
    """Bitácora de accesos y acciones sensibles, la más reciente primero."""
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
            {"accion": accion, "uid": usuario_id, "lim": limite},
        )
        .mappings()
        .all()
    )
    return {"datos": [dict(r) for r in rows], "total": len(rows)}
