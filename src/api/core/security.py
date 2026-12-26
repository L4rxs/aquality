# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Security (Autenticación JWT y Hashing)
Fecha: 2025-01-15
Versión: 2.0.0
Dependencias: PyJWT, bcrypt, pydantic

Descripción:
  Funciones criptográficas para autenticación JWT y manejo de contraseñas.

  Implementa:
  - Hashing seguro de contraseñas (bcrypt, cost=12)
  - Verificación de contraseñas contra hash almacenado
  - Creación y decodificación de tokens JWT (HS256)
  - Obtención de usuario actual desde token

  Patrón de seguridad:
  - SECRET_KEY desde variables de entorno (NUNCA hardcodear)
  - Acceso de 30 min ligado a una sesión en Redis; refresh rotativo (F2)
  - Algoritmo HS256 (estándar industria)

  Uso típico en routers:
    from api.core.security import (
        hash_password, verify_password,
        create_access_token, decode_token,
        get_current_user
    )

    @router.post("/login")
    def login(form_data: OAuth2PasswordRequestForm = Depends()):
        user = authenticate_user(form_data.username, form_data.password)
        if not user:
            raise HTTPException(401, "Credenciales incorrectas")
        token = create_access_token({"sub": user["username"], "rol_id": user["rol_id"]})
        return {"access_token": token, "token_type": "bearer"}
"""

import os
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, WebSocket, status
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWTError
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls, sesiones
from api.core.database import sesion_de_sistema, sesion_de_tarea

# =============================================================================
# CONFIGURACIÓN
# =============================================================================

_CLAVE = os.getenv("SECRET_KEY")

if not _CLAVE:
    raise RuntimeError(
        "SECRET_KEY no encontrada en variables de entorno. "
        'Agregar al archivo .env con: python -c "import secrets; print(secrets.token_hex(32))"'
    )

SECRET_KEY: str = _CLAVE
ALGORITHM = "HS256"

# Roles que existen en la tabla `roles` (sql/legacy/schema.sql, revisión base de Alembic). Cualquier
# require_role debe usar solo estos nombres: el test transversal lo verifica
# contra la base.
TODOS_LOS_ROLES = ["admin", "gerencia", "ingeniero", "operador"]

# Nombres de rol usados por require_role en toda la app (se llena al importar
# los routers). Lo lee el test transversal de seguridad.
ROLES_USADOS: set = set()

# Contexto para hashing (bcrypt con cost=12 por defecto)
# bcrypt directo (sin passlib, abandonado e incompatible con bcrypt>=4.1).
# Los hashes $2a$/$2b$ generados antes por passlib siguen siendo válidos.
BCRYPT_ROUNDS = 12
# bcrypt solo usa los primeros 72 bytes; passlib truncaba en silencio y
# bcrypt>=5 lanza ValueError. Truncamos igual que antes para no romper
# contraseñas existentes.
_BCRYPT_MAX_BYTES = 72


def _pwd_bytes(plain_password: str) -> bytes:
    return plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


# Scheme OAuth2 para extraer token del header Authorization: Bearer <token>
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# =============================================================================
# FUNCIONES DE PASSWORD (Hashing y Verificación)
# =============================================================================


def hash_password(plain_password: str) -> str:
    """
    Hashea contraseña usando bcrypt (cost=12).

    Args:
        plain_password: Contraseña en texto plano del usuario.

    Returns:
        str: Hash bcrypt ($2b$12$...60 caracteres aprox).

    Example:
        >>> hashed = hash_password("MiPassword123!")
        >>> print(hashed[:10])
        $2b$12$ABC...

    Note:
        El hash incluye salt automático (único por contraseña).
        Cost=12 es balance seguridad/rendimiento recomendado para 2025.
        Cada llamada genera hash diferente mêmeo para mismo password (por salt).
    """
    return bcrypt.hashpw(_pwd_bytes(plain_password), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifica contraseña contra hash almacenado.

    Args:
        plain_password: Contraseña a verificar (input del usuario).
        hashed_password: Hash almacenado en BD (de columna hashed_password).

    Returns:
        bool: True si coincide, False si no.

    Security:
        Esta función es resistente a timing attacks (bcrypt implementa esto).
        Siempre retorna True/False, nunca lance excepciones por seguridad.

    Example:
        >>> if verify_password("input", stored_hash):
        ...     print("Acceso concedido")
    """
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(_pwd_bytes(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        # Hash con formato inválido / no bcrypt
        return False


# =============================================================================
# FUNCIONES JWT (Token Creation y Decoding)
# =============================================================================


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """
    Crea token JWT con expiración.

    Args:
        data: Payload a codificar (dict con claims como sub, rol_id, etc.).
        expires_delta: Tiempo hasta expiración (default: ACCESS_TOKEN_MINUTOS, 30 min).

    Returns:
        str: Token JWT codificado (string largo ~300+ caracteres).

    Structure del token:
        Header: {"alg": "HS256", "typ": "JWT"}
        Payload: {"sub": username, "rol_id": 1, "exp": timestamp, "iat": timestamp}
        Signature: HMAC-SHA256 del header+payload con SECRET_KEY

    Example:
        >>> token = create_access_token({"sub": "admin", "rol_id": 1})
        >>> print(len(token))
        347  # longitud típica

    Note:
        El token expira en 30 minutos por defecto. Para que la API lo acepte
        además debe llevar el `sid` de una sesión viva en Redis: usar
        `emitir_tokens()`, que crea la sesión.
    """
    to_encode = data.copy()

    # Calcular fecha expiración
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=sesiones.ACCESO_MINUTOS)

    # Agregar claims estándar JWT
    to_encode.update({"exp": expire, "iat": datetime.now(UTC)})

    # Codificar token
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    return encoded_jwt


def decode_token(token: str) -> dict[str, Any]:
    """
    Decodifica y valida token JWT.

    Args:
        token: Token JWT string (del header Authorization: Bearer xxx).

    Returns:
        dict: Payload decodificado con claims (sub, rol_id, exp, iat).

    Raises:
        HTTPException: 401 si token inválido, expirado, o corrupto.
                  Incluye header WWW-Authenticate: Bearer para clientes.

    Example:
        >>> try:
        ...     payload = decode_token(token)
        ...     print(payload["sub"])  # username
        ... except HTTPException as e:
        ...     print(e.detail)  # "Token inválido o expirado"

    Security:
        Valida: firma (SECRET_KEY), algoritmo (HS256), expiración (exp).
        Si cualquier validación falla → lanza 401 inmediatamente.
        NUNCA retornar info del error que ayude a atacante (solo "inválido/expirado").
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# =============================================================================
# FUNCIÓN DE AUTENTICACIÓN (Usuario + Password → User dict)
# =============================================================================


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    """
    Autentica usuario por username/password contra BD.

    Args:
        username: Username o email del usuario.
        password: Contraseña en texto plano (se hasheará y comparará).

    Returns:
        dict: Datos del usuario si credenciales válidas:
              {"id": int, "username": str, "email": str, "rol_id": int, "rol_nombre": str}
        None: Si credenciales incorrectas o usuario inactivo.

    Security:
        - Consulta parameterizada (SQL injection safe)
        - Password verificada con timing-safe comparison (bcrypt)
        - Usuario inactivo retorna None (no error específico por seguridad)

    Note:
        Esta función NO crea sesión (stateless). Solo verifica credenciales.
        La "sesión" es el token JWT que se crea después con create_access_token().
    """
    # F13: antes de conocer la organización (modo sistema; solo se lee este usuario)
    with sesion_de_sistema() as db:
        # Buscar usuario por username O email (login flexible)
        row = db.execute(
            text("""
            SELECT u.id, u.username, u.email, u.hashed_password,
                   u.role_id AS rol_id, u.is_active AND o.is_active AS activo, r.name as rol_nombre,
                   u.must_change_password AS debe_cambiar_password,
                   u.organization_id AS organizacion_id
            FROM users u
            JOIN organizations o ON o.id = u.organization_id
            LEFT JOIN roles r ON u.role_id = r.id
            WHERE u.username = :uname OR u.email = :uname
        """),
            {"uname": username},
        ).fetchone()

        # Usuario no existe
        if not row:
            return None

        # Usuario inactivo (cuenta deshabilitada)
        if not row.activo:
            return None

        # Verificar contraseña
        if not verify_password(password, row.hashed_password):
            return None

        # Retornar datos sin password hash (NUNCA exponer en responses)
        return {
            "id": row.id,
            "username": row.username,
            "email": row.email,
            "rol_id": row.rol_id,
            "rol_nombre": row.rol_nombre,
            "debe_cambiar_password": bool(row.debe_cambiar_password),
            "organizacion_id": row.organizacion_id,
        }


# =============================================================================
# SESIONES: acceso corto + refresh rotativo (F2)
# =============================================================================

COOKIE_ACCESO = "access_token"
COOKIE_REFRESH = "refresh_token"
# El refresh solo viaja a los endpoints de autenticación, nunca a /tiles ni al
# resto de la API.
RUTA_COOKIE_REFRESH = "/api/v1/auth"


def emitir_tokens(usuario: dict[str, Any], sid: str | None = None, jti: str | None = None) -> dict[str, Any]:
    """
    Crea (o continúa) una sesión y devuelve el token de acceso y el refresh.

    - Sin `sid`: login nuevo → registra la sesión en Redis.
    - Con `sid` y `jti`: rotación de refresh ya validada por `sesiones.rotar_refresh`.
    """
    if sid is None:
        sid, jti = sesiones.crear_sesion(usuario["id"])
    ahora = datetime.now(UTC)
    acceso = create_access_token(
        {
            "sub": usuario["username"],
            "rol_id": usuario.get("rol_id"),
            "user_id": usuario["id"],
            "sid": sid,
            "typ": "access",
        },
        expires_delta=timedelta(minutes=sesiones.ACCESO_MINUTOS),
    )
    refresh = jwt.encode(
        {
            "sub": usuario["username"],
            "user_id": usuario["id"],
            "sid": sid,
            "jti": jti,
            "typ": "refresh",
            "iat": ahora,
            "exp": ahora + timedelta(seconds=sesiones.REFRESH_SEGUNDOS),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    return {
        "access_token": acceso,
        "refresh_token": refresh,
        "sid": sid,
        "expires_in": sesiones.ACCESO_MINUTOS * 60,
        "refresh_expires_in": sesiones.REFRESH_SEGUNDOS,
    }


def _no_autenticado(detalle: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detalle,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _sin_prefijo(token: str | None) -> str | None:
    if token and token.startswith("Bearer "):
        return token.split(" ", 1)[1]
    return token or None


def token_de_request(request: Request) -> str | None:
    """Cookie httpOnly primero; el header Authorization queda para scripts y tests."""
    token = _sin_prefijo(request.cookies.get(COOKIE_ACCESO))
    if token:
        return token
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1]
    return None


def usuario_desde_token(token: str | None) -> dict[str, Any]:
    """
    Valida un token de acceso: firma, expiración, tipo, sesión viva en Redis
    y usuario activo en la base. Lanza 401 si algo falla.
    """
    if not token:
        raise _no_autenticado()
    payload = decode_token(token)

    if payload.get("typ", "access") != "access":
        raise _no_autenticado("Token inválido o expirado")
    username: str | None = payload.get("sub")
    if not username:
        raise _no_autenticado("Token sin identidad válida (sin claim 'sub')")

    # Sesión viva: sin `sid` (tokens anteriores a F2) o con sesión revocada → 401
    sid = payload.get("sid")
    if not sid:
        raise _no_autenticado("Sesión no válida. Inicia sesión de nuevo.")
    uid_sesion = sesiones.usuario_de_sesion(sid)
    if uid_sesion is None:
        raise _no_autenticado("Sesión cerrada o vencida. Inicia sesión de nuevo.")

    # F13: la organización del usuario aún no se conoce (modo sistema, solo esta fila)
    with sesion_de_sistema() as db:
        user = db.execute(
            text("""
            SELECT u.id, u.username, u.email, u.role_id AS rol_id, u.is_active AS activo,
                   u.must_change_password AS debe_cambiar_password,
                   u.organization_id AS organizacion_id, o.is_active AS organizacion_activa
            FROM users u
            JOIN organizations o ON o.id = u.organization_id
            WHERE u.username = :u
        """),
            {"u": username},
        ).fetchone()

    if not user or not user.activo or user.id != uid_sesion:
        raise _no_autenticado("Usuario inactivo o no existe")
    if not user.organizacion_activa:
        raise _no_autenticado("La organización del usuario está desactivada")

    # Desde aquí, toda transacción de la petición queda limitada a su organización
    rls.fijar(rls.de_organizacion(user.organizacion_id, user.id))

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "rol_id": user.rol_id,
        "sid": sid,
        "debe_cambiar_password": bool(user.debe_cambiar_password),
        "organizacion_id": user.organizacion_id,
    }


async def get_current_user(request: Request) -> dict[str, Any]:
    """
    Usuario autenticado de la petición (cookie httpOnly o Authorization: Bearer).

    Raises:
        HTTPException 401: sin token, token inválido/expirado, sesión revocada
                           o usuario inactivo.
        HTTPException 503: Redis no disponible (no se puede verificar la sesión).
    """
    return usuario_desde_token(token_de_request(request))


def usuario_de_websocket(websocket: WebSocket) -> dict[str, Any]:
    """
    Usuario de un WebSocket. Solo se lee la cookie httpOnly: un token en la
    query string termina en los logs del proxy y del servidor.
    """
    return usuario_desde_token(_sin_prefijo(websocket.cookies.get(COOKIE_ACCESO)))


def rol_de_usuario(usuario_id: int) -> str | None:
    with sesion_de_tarea() as db:
        return db.execute(
            text("""
            SELECT r.name AS nombre FROM roles r
            JOIN users u ON u.role_id = r.id
            WHERE u.id = :uid
        """),
            {"uid": usuario_id},
        ).scalar()


def instalacion_de_una_organizacion() -> bool:
    """True si la instalación tiene una sola organización (todos los contadores son suyos)."""
    with sesion_de_sistema() as db:
        return db.execute(text("SELECT aq_single_org()")).scalar() is not None


def cuentas_solo_de(valores: list[str], organizacion_id: int) -> set[str]:
    """
    De los nombres de usuario o correos dados (en minúsculas), los que son **solo** de la organización.

    Se consulta en modo sistema para ver también las cuentas ajenas: si un mismo texto es el
    usuario de una organización y el correo de otra, el contador es compartido y ninguna lo ve.
    """
    if not valores:
        return set()
    with sesion_de_sistema() as db:
        filas = db.execute(
            text("""
                SELECT v.valor
                  FROM unnest(CAST(:valores AS text[])) AS v(valor)
                  JOIN users u ON lower(u.username) = v.valor OR lower(u.email) = v.valor
                 GROUP BY v.valor
                HAVING bool_and(u.organization_id = :org)
            """),
            {"valores": valores, "org": organizacion_id},
        )
        return set(filas.scalars())


def rol_vigente(db: Session, usuario_id: int) -> str | None:
    """
    Rol del usuario si aún puede usar la plataforma; None si no (S0, P1-03).

    Para conexiones largas (WebSocket): la cuenta y su organización siguen activas y no
    quedó con una contraseña inicial por cambiar.
    """
    return db.execute(
        text("""
        SELECT r.name AS nombre FROM users u
        JOIN roles r ON r.id = u.role_id
        JOIN organizations o ON o.id = u.organization_id
        WHERE u.id = :uid AND u.is_active AND o.is_active AND NOT COALESCE(u.must_change_password, FALSE)
    """),
        {"uid": usuario_id},
    ).scalar()


# F27b: con la contraseña inicial puesta por un admin, la API solo deja ver el perfil,
# cambiar la contraseña y verificar o cerrar la sesión.
RUTAS_CON_PASSWORD_INICIAL = ("/auth/me", "/auth/cambiar-password", "/auth/sesion")


def require_role(allowed_roles: list):
    """
    Generador de dependencias para RBAC (Role-Based Access Control).

    Uso:
        @router.get("/recurso")
        def recurso(current_user: dict = Depends(require_role(["admin", "ingeniero"]))):
            ...

    Args:
        allowed_roles: nombres de rol de la tabla `roles` (ver TODOS_LOS_ROLES).

    Returns:
        Callable: dependencia que devuelve el usuario con `rol_nombre`.

    Raises:
        HTTPException 401: sin sesión válida (vía get_current_user).
        HTTPException 403: el rol del usuario no está en `allowed_roles`.
    """
    ROLES_USADOS.update(allowed_roles)

    async def role_checker(request: Request, user: dict = Depends(get_current_user)):
        """Valida que el usuario tenga uno de los roles permitidos."""
        if user.get("debe_cambiar_password") and not request.url.path.endswith(RUTAS_CON_PASSWORD_INICIAL):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Debe cambiar la contraseña inicial antes de continuar",
                headers={"X-Debe-Cambiar-Password": "1"},
            )
        rol_nombre = rol_de_usuario(user["id"])
        if not rol_nombre:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=f"Rol no encontrado para usuario {user['id']}"
            )
        if rol_nombre not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso denegado. Rol '{rol_nombre}' no autorizado. Se requieren roles: {allowed_roles}",
            )
        return {**user, "rol_nombre": rol_nombre}

    # El test transversal de F2 lee los roles de cada ruta en este atributo
    setattr(role_checker, "roles_permitidos", list(allowed_roles))  # noqa: B010
    return role_checker
