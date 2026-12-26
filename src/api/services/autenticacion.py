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

from api.core import bitacora, sesiones
from api.core.errores import ErrorDeDominio
from api.core.security import (
    ALGORITHM,
    SECRET_KEY,
    authenticate_user,
    cuentas_solo_de,
    emitir_tokens,
    hash_password,
    instalacion_de_una_organizacion,
    verify_password,
)


def _bloqueado(segundos: int) -> ErrorDeDominio:
    minutos = max(1, -(-segundos // 60))
    return ErrorDeDominio(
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
    ip = bitacora.ip_de(request) or "desconocida"
    usuario_txt = (username or "").strip()

    bloqueo = sesiones.bloqueo_login(ip, usuario_txt)
    if bloqueo:
        bitacora.registrar(bitacora.LOGIN_BLOQUEADO, request=request, username=usuario_txt, exito=False)
        raise _bloqueado(bloqueo)

    usuario = authenticate_user(usuario_txt, password)
    if not usuario:
        bloqueo = sesiones.registrar_fallo_login(ip, usuario_txt)
        bitacora.registrar(bitacora.LOGIN_FALLIDO, request=request, username=usuario_txt, exito=False)
        if bloqueo:
            raise _bloqueado(bloqueo)
        raise ErrorDeDominio(401, "Credenciales incorrectas", headers={"WWW-Authenticate": "Bearer"})

    sesiones.limpiar_fallos_usuario(usuario_txt)
    # F6: un login correcto también descuenta un fallo de su IP (NAT compartido)
    sesiones.descontar_fallo_ip(ip)
    tokens = emitir_tokens(usuario)
    db.execute(text("UPDATE users SET last_login = NOW() WHERE id = :uid"), {"uid": usuario["id"]})
    db.commit()
    bitacora.registrar(bitacora.LOGIN_OK, request=request, usuario=usuario)
    return usuario, tokens


def renovar(db: Session, request: Request, refresh: str | None) -> dict[str, Any]:
    """Rota el *refresh* y emite tokens nuevos de la misma sesión.

    401 si no hay *refresh*, venció, la sesión fue revocada o el *refresh* ya
    se había usado (en ese caso se revoca la sesión: alguien copió la cookie).
    """
    if not refresh:
        raise ErrorDeDominio(401, "Sin sesión para renovar")
    try:
        payload = jwt.decode(refresh, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ErrorDeDominio(401, "Sesión vencida. Inicia sesión de nuevo.") from exc
    if payload.get("typ") != "refresh" or not payload.get("sid") or not payload.get("jti"):
        raise ErrorDeDominio(401, "Sesión no válida")

    sid = payload["sid"]
    resultado, nuevo_jti = sesiones.rotar_refresh(sid, payload["jti"])
    if resultado == -1:
        bitacora.registrar(
            bitacora.REFRESH_REUTILIZADO,
            request=request,
            username=payload.get("sub"),
            exito=False,
            detalle={"sesion_revocada": True},
        )
    if resultado != 1:
        raise ErrorDeDominio(401, "Sesión cerrada o vencida. Inicia sesión de nuevo.")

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
        sesiones.revocar_sesion(sid)
        raise ErrorDeDominio(401, "Usuario inactivo o no existe")
    usuario = {"id": row.id, "username": row.username, "email": row.email, "rol_id": row.rol_id}
    return emitir_tokens(usuario, sid=sid, jti=nuevo_jti)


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
        raise ErrorDeDominio(401, "No hay sesión activa")
    sesiones.revocar_sesion(sid)
    bitacora.registrar(bitacora.LOGOUT, request=request, username=username)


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
        raise ErrorDeDominio(404, "Usuario no encontrado (inconsistencia token-BD)")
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
        raise ErrorDeDominio(400, "Password actual incorrecta")
    if verify_password(nueva, row.hashed_password):
        raise ErrorDeDominio(400, "La contraseña nueva debe ser distinta de la actual")
    db.execute(
        text("UPDATE users SET hashed_password = :hash, must_change_password = FALSE WHERE id = :uid"),
        {"hash": hash_password(nueva), "uid": usuario["id"]},
    )
    db.commit()
    revocadas = sesiones.revocar_sesiones_usuario(usuario["id"], excepto=usuario.get("sid"))
    bitacora.registrar(
        bitacora.CAMBIO_PASSWORD, request=request, usuario=usuario, detalle={"sesiones_revocadas": revocadas}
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
    contadores = sesiones.contadores_login()
    unica = instalacion_de_una_organizacion()
    if not unica:
        propias = cuentas_solo_de(
            [c["valor"] for c in contadores if c["tipo"] == "usuario"], usuario["organizacion_id"]
        )
        contadores = [c for c in contadores if c["tipo"] == "usuario" and c["valor"] in propias]
    return {
        "maximo_fallos": sesiones.LOGIN_MAX_FALLOS,
        "bloqueo_minutos": sesiones.LOGIN_BLOQUEO_SEGUNDOS // 60,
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
    if not instalacion_de_una_organizacion():
        if tipo == "ip":
            raise ErrorDeDominio(
                403,
                "Los bloqueos por IP son comunes a todas las organizaciones de la instalación: "
                f"vencen solos en {sesiones.LOGIN_BLOQUEO_SEGUNDOS // 60} min.",
            )
        if valor not in cuentas_solo_de([valor], usuario["organizacion_id"]):
            raise ErrorDeDominio(404, f"No hay intentos fallidos registrados para {tipo} '{valor}'")
    previos = sesiones.desbloquear_login(tipo, valor)
    if previos is None:
        raise ErrorDeDominio(404, f"No hay intentos fallidos registrados para {tipo} '{valor}'")
    bitacora.registrar(
        bitacora.LOGIN_DESBLOQUEADO,
        request=request,
        usuario=usuario,
        recurso=f"{tipo}:{valor}",
        detalle={
            "tipo": tipo,
            "valor": valor,
            "fallos_previos": previos,
            "estaba_bloqueado": previos >= sesiones.LOGIN_MAX_FALLOS,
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
