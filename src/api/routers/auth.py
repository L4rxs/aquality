# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Autenticación (Login y Perfil)
Fecha: 2025-01-15
Versión: 2.0.0
Dependencias: fastapi.security, pydantic, sqlalchemy, api.core.security

Descripción:
  Endpoints de autenticación JWT para Aquality.

  Expone:
  - POST /api/v1/auth/login    → token de acceso (30 min) + refresh rotativo en cookie httpOnly
  - POST /api/v1/auth/refresh  → renueva la sesión con el refresh (lo rota)
  - POST /api/v1/auth/logout   → revoca la sesión en Redis y borra las cookies
  - GET  /api/v1/auth/me       → perfil del usuario autenticado
  - GET  /api/v1/auth/sesion   → 204 si hay sesión válida (forward_auth de Caddy para /tiles)
  - GET  /api/v1/auth/accesos  → bitácora de accesos y acciones sensibles (admin)

  Flujo de autenticación:
  1. Cliente envía username + password (form-urlencoded o JSON)
  2. Server verifica contra BD (authenticate_user())
  3. Si válido → genera token JWT (create_access_token())
  4. Cliente recibe token y lo guarda (localStorage / httpOnly cookie)
  5. En requests siguientes → Header: Authorization: Bearer <token>
  6. Server decodifica token (decode_token() via get_current_user())
  7. Endpoint ejecuta con usuario identificado

  Seguridad implementada (F2):
  - Contraseñas hasheadas con bcrypt (nunca almacenadas en texto plano)
  - Tokens JWT firmados con HS256 (SECRET_KEY del .env)
  - Acceso de 30 min ligado a una sesión en Redis; cerrar sesión o cambiar la
    contraseña la revoca y el token deja de servir al instante (401)
  - Refresh rotativo en cookie httpOnly limitada a /api/v1/auth; reutilizar un
    refresh ya usado revoca la sesión
  - Límite de intentos en Redis, por IP y por usuario por separado: al décimo
    fallo responde 429 con Retry-After
  - Bitácora `bitacora_accesos` con usuario, IP y fecha
"""

from datetime import datetime
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import bitacora, sesiones
from api.core.security import (
    ALGORITHM,
    COOKIE_ACCESO,
    COOKIE_REFRESH,
    RUTA_COOKIE_REFRESH,
    SECRET_KEY,
    TODOS_LOS_ROLES,
    authenticate_user,
    emitir_tokens,
    hash_password,
    require_role,
    token_de_request,
    verify_password,
)
from api.deps import get_db
from core.config import settings

router = APIRouter(prefix="/auth", tags=["Autenticación"])

# =============================================================================
# SCHEMAS PYDANTIC (Respuestas de Auth)
# =============================================================================


class TokenResponse(BaseModel):
    """Schema para respuesta de login exitoso."""

    access_token: str = Field(..., description="Token JWT Bearer (usar en header Authorization)")
    token_type: str = Field(default="bearer", description="Tipo de token (siempre 'bearer' para JWT)")
    expires_in: int = Field(
        default=1800, description="Tiempo de vida del token de acceso en segundos (30 min por defecto)"
    )
    user_info: dict = Field(..., description="Datos básicos del usuario autenticado")


class UserResponse(BaseModel):
    """Schema para perfil de usuario (GET /me)."""

    id: int
    username: str
    email: str | None
    nombre_completo: str | None
    rol_id: int
    rol_nombre: str
    ultimo_login: datetime | None


class ChangePasswordRequest(BaseModel):
    """Schema para cambio de contraseña (futuro)."""

    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=100)


# =============================================================================
# ENDPOINTS PÚBLICOS (Sin auth requerido)
# =============================================================================


def _fijar_cookies(response: Response, tokens: dict) -> None:
    """Acceso y refresh en cookies httpOnly. El refresh solo viaja a /api/v1/auth."""
    produccion = settings.app_env == "production"
    samesite: Literal["strict", "lax"] = "strict" if produccion else "lax"
    response.set_cookie(
        key=COOKIE_ACCESO,
        value=f"Bearer {tokens['access_token']}",
        httponly=True,
        secure=produccion,
        samesite=samesite,
        max_age=tokens["expires_in"],
        path="/",
    )
    response.set_cookie(
        key=COOKIE_REFRESH,
        value=tokens["refresh_token"],
        httponly=True,
        secure=produccion,
        samesite=samesite,
        max_age=tokens["refresh_expires_in"],
        path=RUTA_COOKIE_REFRESH,
    )


def _borrar_cookies(response: Response) -> None:
    response.delete_cookie(COOKIE_ACCESO, path="/")
    response.delete_cookie(COOKIE_REFRESH, path=RUTA_COOKIE_REFRESH)


def _respuesta_bloqueo(segundos: int) -> HTTPException:
    minutos = max(1, -(-segundos // 60))
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=(
            "Demasiados intentos fallidos. Por seguridad, el ingreso quedó bloqueado "
            f"temporalmente. Intenta de nuevo en {minutos} min."
        ),
        headers={"Retry-After": str(segundos)},
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    responses={429: {"description": "Bloqueo temporal por exceso de intentos fallidos (Retry-After)"}},
)
def login(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """
    Autentica al usuario, abre una sesión y fija las cookies httpOnly.

    - 401 si las credenciales son incorrectas o el usuario está inactivo.
    - 429 con `Retry-After` (segundos) cuando la IP o el usuario acumulan
      `LOGIN_MAX_FALLOS` (10) intentos fallidos. El bloqueo dura
      `LOGIN_BLOQUEO_MINUTOS` (15) y aplica aunque la contraseña sea correcta.

    Body (application/x-www-form-urlencoded): username=...&password=...
    """
    ip = bitacora.ip_de(request) or "desconocida"
    usuario_txt = (form_data.username or "").strip()

    bloqueo = sesiones.bloqueo_login(ip, usuario_txt)
    if bloqueo:
        bitacora.registrar(bitacora.LOGIN_BLOQUEADO, request=request, username=usuario_txt, exito=False)
        raise _respuesta_bloqueo(bloqueo)

    user_dict = authenticate_user(usuario_txt, form_data.password)

    if not user_dict:
        bloqueo = sesiones.registrar_fallo_login(ip, usuario_txt)
        bitacora.registrar(bitacora.LOGIN_FALLIDO, request=request, username=usuario_txt, exito=False)
        if bloqueo:
            raise _respuesta_bloqueo(bloqueo)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
            headers={"WWW-Authenticate": "Bearer"},
        )

    sesiones.limpiar_fallos_usuario(usuario_txt)
    # F6: un login correcto también descuenta un fallo de su IP (NAT compartido)
    sesiones.descontar_fallo_ip(ip)
    tokens = emitir_tokens(user_dict)

    db.execute(
        text("""
        UPDATE usuarios SET ultimo_login = NOW() WHERE id = :uid
    """),
        {"uid": user_dict["id"]},
    )
    db.commit()

    _fijar_cookies(response, tokens)
    bitacora.registrar(bitacora.LOGIN_OK, request=request, usuario=user_dict)

    return TokenResponse(
        access_token=tokens["access_token"],
        token_type="bearer",
        expires_in=tokens["expires_in"],
        user_info={
            "id": user_dict["id"],
            "username": user_dict["username"],
            "email": user_dict.get("email"),
            "rol_id": user_dict["rol_id"],
            "rol_nombre": user_dict.get("rol_nombre", "desconocido"),
        },
    )


@router.post("/refresh", status_code=status.HTTP_200_OK)
def renovar_sesion(request: Request, response: Response, db: Session = Depends(get_db)):
    """
    Renueva el token de acceso con el refresh de la cookie httpOnly y lo rota.

    Se autentica con la cookie `refresh_token` (no con el token de acceso, que
    puede estar vencido). 401 si no hay refresh, si venció, si la sesión fue
    revocada o si el refresh ya se había usado (en ese caso se revoca la
    sesión completa: indica que alguien copió la cookie).
    """
    crudo = request.cookies.get(COOKIE_REFRESH)
    if not crudo:
        raise HTTPException(status_code=401, detail="Sin sesión para renovar")
    try:
        payload = jwt.decode(crudo, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        _borrar_cookies(response)
        raise HTTPException(status_code=401, detail="Sesión vencida. Inicia sesión de nuevo.") from exc
    if payload.get("typ") != "refresh" or not payload.get("sid") or not payload.get("jti"):
        raise HTTPException(status_code=401, detail="Sesión no válida")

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
        raise HTTPException(status_code=401, detail="Sesión cerrada o vencida. Inicia sesión de nuevo.")

    row = db.execute(
        text("""
        SELECT id, username, email, rol_id, activo FROM usuarios WHERE id = :uid
    """),
        {"uid": payload.get("user_id")},
    ).fetchone()
    if not row or not row.activo or row.username != payload.get("sub"):
        sesiones.revocar_sesion(sid)
        raise HTTPException(status_code=401, detail="Usuario inactivo o no existe")

    usuario = {"id": row.id, "username": row.username, "email": row.email, "rol_id": row.rol_id}
    tokens = emitir_tokens(usuario, sid=sid, jti=nuevo_jti)
    _fijar_cookies(response, tokens)
    return {"access_token": tokens["access_token"], "token_type": "bearer", "expires_in": tokens["expires_in"]}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def cerrar_sesion(request: Request, response: Response):
    """
    Revoca la sesión en Redis y borra las cookies. Desde ese momento el token
    de acceso y el refresh de esa sesión responden 401.

    Identifica la sesión por el token de acceso o, si ya venció, por el
    refresh. 401 si no hay ninguna sesión que cerrar.
    """
    sid = None
    username = None
    for crudo, tipo in ((token_de_request(request), "access"), (request.cookies.get(COOKIE_REFRESH), "refresh")):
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
        raise HTTPException(status_code=401, detail="No hay sesión activa")

    sesiones.revocar_sesion(sid)
    _borrar_cookies(response)
    bitacora.registrar(bitacora.LOGOUT, request=request, username=username)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/sesion", status_code=status.HTTP_204_NO_CONTENT)
def verificar_sesion(current_user: dict = Depends(require_role(TODOS_LOS_ROLES))):
    """
    204 si la petición trae una sesión válida; 401 si no.

    Lo usa Caddy (`forward_auth`) antes de entregar cada tesela de Martin en
    `/tiles`: sin sesión no hay teselas de la red.
    """
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
def get_perfil_actual(current_user: dict = Depends(require_role(TODOS_LOS_ROLES)), db: Session = Depends(get_db)):
    """
    Retorna perfil del usuario autenticado actualmente.

    Requiere token válido en header: Authorization: Bearer <token>

    Args:
        current_user: Dict inyectado por get_current_user() desde token JWT.
        db: Sesión BD.

    Returns:
        UserInfo: Datos del usuario (sin password hash).

    Raises:
        HTTPException: 401 si token inválido/expirado (via get_current_user).

    Example (curl):
        # Con token válido
        curl -s http://localhost:8000/api/v1/auth/me \\
          -H "Authorization: Bearer $TOKEN" | jq '{username, email, rol}'

        # Sin token (debe fallar)
        curl -s http://localhost:8000/api/v1/auth/me | jq '.detail'
        # Output: "Token inválido o expirado" (o similar)
    """
    # Obtener datos completos del usuario (incluyendo rol nombre)
    row = db.execute(
        text("""
        SELECT u.id, u.username, u.email, u.nombre_completo,
               u.rol_id, u.ultimo_login, r.nombre as rol_nombre
        FROM usuarios u
        LEFT JOIN roles r ON u.rol_id = r.id
        WHERE u.id = :uid
    """),
        {"uid": current_user["id"]},
    ).fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado (inconsistencia token-BD)"
        )

    return UserResponse(
        id=row.id,
        username=row.username,
        email=row.email,
        nombre_completo=row.nombre_completo,
        rol_id=row.rol_id,
        rol_nombre=row.rol_nombre or "desconocido",
        ultimo_login=row.ultimo_login,
    )


# =============================================================================
# ENDPOINTS PROTEGIDOS (Requieren auth + rol específico)
# =============================================================================


@router.post("/cambiar-password", status_code=status.HTTP_200_OK)
def cambiar_password(
    request: ChangePasswordRequest,
    http_request: Request,
    current_user: dict = Depends(require_role(TODOS_LOS_ROLES)),
    db: Session = Depends(get_db),
):
    """
    Cambia contraseña del usuario autenticado.

    Requiere:
    - Token válido (via get_current_user)
    - Password actual correcto (verificación antes de cambiar)
    - Nueva password cumple políticas (mínimo 8 chars)

    Args:
        request: Objeto con current_password y new_password.
        current_user: Usuario autenticado (del token).
        db: Sesión BD.

    Returns:
        dict: Confirmación de cambio.

    Raises:
        HTTPException: 400 si password actual incorrecta.
        HTTPException: 401 si token inválido.
    """
    # Verificar password actual
    row = db.execute(
        text("""
        SELECT hashed_password FROM usuarios WHERE id = :uid
    """),
        {"uid": current_user["id"]},
    ).fetchone()

    if not row or not verify_password(request.current_password, row.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password actual incorrecta")

    # Hashear nueva password y actualizar
    new_hash = hash_password(request.new_password)

    db.execute(
        text("""
        UPDATE usuarios SET hashed_password = :hash WHERE id = :uid
    """),
        {"hash": new_hash, "uid": current_user["id"]},
    )
    db.commit()

    # Las demás sesiones del usuario quedan revocadas (401 desde ya); la
    # sesión desde la que se cambió la contraseña sigue abierta.
    revocadas = sesiones.revocar_sesiones_usuario(current_user["id"], excepto=current_user.get("sid"))
    bitacora.registrar(
        bitacora.CAMBIO_PASSWORD, request=http_request, usuario=current_user, detalle={"sesiones_revocadas": revocadas}
    )

    return {
        "mensaje": "Password actualizada exitosamente",
        "usuario_id": current_user["id"],
        "sesiones_revocadas": revocadas,
    }


# =============================================================================
# Bloqueos de login (F6): ver y levantar desde la interfaz, solo admin
# =============================================================================


class DesbloqueoRequest(BaseModel):
    tipo: str = Field(..., pattern="^(ip|usuario)$", description="ip o usuario")
    valor: str = Field(..., min_length=1, max_length=150)


@router.get("/bloqueos")
def listar_bloqueos(current_user: dict = Depends(require_role(["admin"]))):
    """
    Contadores de intentos fallidos de login vigentes, por IP y por usuario
    (Redis). `bloqueado` indica que alcanzó el máximo y responde 429 hasta que
    venza `segundos_restantes` o un admin lo levante. Solo `admin`.
    """
    return {
        "maximo_fallos": sesiones.LOGIN_MAX_FALLOS,
        "bloqueo_minutos": sesiones.LOGIN_BLOQUEO_SEGUNDOS // 60,
        "contadores": sesiones.contadores_login(),
    }


@router.post("/bloqueos/desbloquear")
def desbloquear_login(
    body: DesbloqueoRequest,
    request: Request,
    current_user: dict = Depends(require_role(["admin"])),
):
    """
    Levanta el bloqueo (borra el contador) de una IP o de un usuario. Queda en
    `bitacora_accesos` (`login_desbloqueado`) con quién, a quién y cuántos
    fallos tenía. 404 si no había contador. Solo `admin`.
    """
    valor = body.valor.strip()
    previos = sesiones.desbloquear_login(body.tipo, valor)
    if previos is None:
        raise HTTPException(status_code=404, detail=f"No hay intentos fallidos registrados para {body.tipo} '{valor}'")
    bitacora.registrar(
        bitacora.LOGIN_DESBLOQUEADO,
        request=request,
        usuario=current_user,
        recurso=f"{body.tipo}:{valor}",
        detalle={
            "tipo": body.tipo,
            "valor": valor,
            "fallos_previos": previos,
            "estaba_bloqueado": previos >= sesiones.LOGIN_MAX_FALLOS,
        },
    )
    return {"tipo": body.tipo, "valor": valor, "fallos_previos": previos, "desbloqueado": True}


@router.get("/accesos")
def listar_accesos(
    limite: int = Query(100, ge=1, le=1000),
    accion: str | None = Query(None, max_length=60),
    usuario_id: int | None = Query(None),
    current_user: dict = Depends(require_role(["admin"])),
    db: Session = Depends(get_db),
):
    """Bitácora de inicios de sesión y acciones sensibles, la más reciente primero. Solo `admin`."""
    rows = (
        db.execute(
            text("""
        SELECT id, fecha, usuario_id, username, ip, accion, exito, recurso, detalle
        FROM bitacora_accesos
        WHERE (CAST(:accion AS TEXT) IS NULL OR accion = :accion)
          AND (CAST(:uid AS INTEGER) IS NULL OR usuario_id = :uid)
        ORDER BY fecha DESC, id DESC
        LIMIT :lim
    """),
            {"accion": accion, "uid": usuario_id, "lim": limite},
        )
        .mappings()
        .all()
    )
    return {"datos": [dict(r) for r in rows], "total": len(rows)}
