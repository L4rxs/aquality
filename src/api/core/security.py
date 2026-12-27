# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Security: JWT authentication and password hashing.

- Password hashing and verification (bcrypt, cost 12).
- Creation and decoding of JWT tokens (HS256).
- Current user from the token.

SECRET_KEY always comes from the environment. Access lasts 30 min and is tied to a session
in Redis, with a rotating refresh token (F2).

Typical use in routers:

    from api.core.security import get_current_user, require_role

    @router.get("/recurso")
    def resource(current_user: dict = Depends(require_role(["admin"]))):
        ...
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

from api.core import rls, sessions
from api.core.database import system_session, task_session

# =============================================================================
# CONFIGURATION
# =============================================================================

_KEY = os.getenv("SECRET_KEY")

if not _KEY:
    raise RuntimeError(
        "SECRET_KEY no encontrada en variables de entorno. "
        'Agregar al archivo .env con: python -c "import secrets; print(secrets.token_hex(32))"'
    )

SECRET_KEY: str = _KEY
ALGORITHM = "HS256"

# Roles that exist in the `roles` table (sql/legacy/schema.sql, Alembic base revision). Every require_role must use
# only these names: the cross-cutting test checks it against the database.
ALL_ROLES = ["admin", "gerencia", "ingeniero", "operador"]

# Role names used by require_role across the app (filled when the routers are imported). The cross-cutting security
# test reads it.
USED_ROLES: set = set()

# bcrypt used directly, cost 12 (without passlib, abandoned and incompatible with bcrypt>=4.1). The $2a$/$2b$ hashes
# passlib produced are still valid.
BCRYPT_ROUNDS = 12
# bcrypt only uses the first 72 bytes; passlib truncated silently and bcrypt>=5 raises ValueError. Truncate as before
# so existing passwords keep working.
_BCRYPT_MAX_BYTES = 72


def _pwd_bytes(plain_password: str) -> bytes:
    return plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]


# OAuth2 scheme that takes the token from the header Authorization: Bearer <token>
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# =============================================================================
# PASSWORDS (hashing and verification)
# =============================================================================


def hash_password(plain_password: str) -> str:
    """
    Hashes a password with bcrypt (cost 12).

    Args:
        plain_password: the user's password in plain text.

    Returns:
        str: bcrypt hash ($2b$12$..., about 60 characters).

    Note:
        The hash includes an automatic salt, so each call gives a different hash for the
        same password.
    """
    return bcrypt.hashpw(_pwd_bytes(plain_password), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Checks a password against the stored hash.

    Args:
        plain_password: password to check (user input).
        hashed_password: hash stored in the database (column hashed_password).

    Returns:
        bool: True if it matches, False otherwise.

    Security:
        bcrypt compares in constant time. It always returns True/False and never raises.
    """
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(_pwd_bytes(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        # Hash with an invalid format / not bcrypt
        return False


# =============================================================================
# JWT (creation and decoding)
# =============================================================================


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    """
    Creates a JWT token with an expiration.

    Args:
        data: payload to encode (dict with claims such as sub, role_id).
        expires_delta: time until expiration (default: ACCESS_TOKEN_MINUTOS, 30 min).

    Returns:
        str: encoded JWT token.

    Structure of the token:
        Header: {"alg": "HS256", "typ": "JWT"}
        Payload: {"sub": username, "role_id": 1, "exp": timestamp, "iat": timestamp}
        Signature: HMAC-SHA256 of header+payload with SECRET_KEY

    Note:
        For the API to accept it, the token must also carry the `sid` of a live session in
        Redis: use `issue_tokens()`, which creates the session.
    """
    to_encode = data.copy()

    # Expiration date
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=sessions.ACCESS_MINUTES)

    # Standard JWT claims
    to_encode.update({"exp": expire, "iat": datetime.now(UTC)})

    # Codificar token
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    return encoded_jwt


def decode_token(token: str) -> dict[str, Any]:
    """
    Decodes and validates a JWT token.

    Args:
        token: JWT token (from the header Authorization: Bearer xxx).

    Returns:
        dict: decoded payload with its claims (sub, role_id, exp, iat).

    Raises:
        HTTPException: 401 if the token is invalid, expired or corrupt, with the header
                  WWW-Authenticate: Bearer.

    Security:
        Validates the signature (SECRET_KEY), the algorithm (HS256) and the expiration. The
        message never says more than "invalid or expired".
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
# AUTHENTICATION (user + password → user dict)
# =============================================================================


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    """
    Authenticates a user by username/password against the database.

    Args:
        username: the user's username or email.
        password: password in plain text (hashed and compared).

    Returns:
        dict: the user's data if the credentials are valid:
              {"id": int, "username": str, "email": str, "role_id": int, "role_name": str}
        None: wrong credentials or inactive user (never a specific error, for security).

    Note:
        This function does not create a session; it only checks credentials.
    """
    # F13: before the organization is known (system mode; only this user is read)
    with system_session() as db:
        # Look up the user by username OR email
        row = db.execute(
            text("""
            SELECT u.id, u.username, u.email, u.hashed_password,
                   u.role_id, u.is_active AND o.is_active AS is_active, r.name as role_name,
                   u.must_change_password,
                   u.organization_id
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
        if not row.is_active:
            return None

        # Check the password
        if not verify_password(password, row.hashed_password):
            return None

        # Return the data without the password hash (it must never reach a response)
        return {
            "id": row.id,
            "username": row.username,
            "email": row.email,
            "role_id": row.role_id,
            "role_name": row.role_name,
            "must_change_password": bool(row.must_change_password),
            "organization_id": row.organization_id,
        }


# =============================================================================
# SESIONES: acceso corto + refresh rotativo (F2)
# =============================================================================

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
# The refresh token only travels to the authentication endpoints, never to /tiles or the rest of the API.
REFRESH_COOKIE_PATH = "/api/v1/auth"


def issue_tokens(user: dict[str, Any], sid: str | None = None, jti: str | None = None) -> dict[str, Any]:
    """
    Creates (or continues) a session and returns the access and refresh tokens.

    - Without `sid`: new login → registers the session in Redis.
    - With `sid` and `jti`: refresh rotation already validated by `sessions.rotate_refresh`.
    """
    if sid is None:
        sid, jti = sessions.create_session(user["id"])
    now = datetime.now(UTC)
    access = create_access_token(
        {
            "sub": user["username"],
            "role_id": user.get("role_id"),
            "user_id": user["id"],
            "sid": sid,
            "typ": "access",
        },
        expires_delta=timedelta(minutes=sessions.ACCESS_MINUTES),
    )
    refresh = jwt.encode(
        {
            "sub": user["username"],
            "user_id": user["id"],
            "sid": sid,
            "jti": jti,
            "typ": "refresh",
            "iat": now,
            "exp": now + timedelta(seconds=sessions.REFRESH_SECONDS),
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )
    return {
        "access_token": access,
        "refresh_token": refresh,
        "sid": sid,
        "expires_in": sessions.ACCESS_MINUTES * 60,
        "refresh_expires_in": sessions.REFRESH_SECONDS,
    }


def _not_authenticated(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _without_prefix(token: str | None) -> str | None:
    if token and token.startswith("Bearer "):
        return token.split(" ", 1)[1]
    return token or None


def token_from_request(request: Request) -> str | None:
    """httpOnly cookie first; the Authorization header is for scripts and tests."""
    token = _without_prefix(request.cookies.get(ACCESS_COOKIE))
    if token:
        return token
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header.split(" ", 1)[1]
    return None


# E0c: keys of the service accounts (api.core.service_accounts). They are not sessions.
SERVICE_KEY_PREFIX = "aqs_"


def service_key_from_request(request: Request) -> str | None:
    """Service account key of the ``Authorization`` header, also if there is a session cookie."""
    scheme, _, value = request.headers.get("Authorization", "").strip().partition(" ")
    value = value.strip()
    return value if scheme.lower() == "bearer" and value.startswith(SERVICE_KEY_PREFIX) else None


def user_from_token(token: str | None) -> dict[str, Any]:
    """
    Validates an access token: signature, expiration, type, live session in Redis
    and active user in the database. Raises 401 if anything fails.
    """
    if not token:
        raise _not_authenticated()
    payload = decode_token(token)

    if payload.get("typ", "access") != "access":
        raise _not_authenticated("Token inválido o expirado")
    username: str | None = payload.get("sub")
    if not username:
        raise _not_authenticated("Token sin identidad válida (sin claim 'sub')")

    # Live session: without `sid` (tokens from before F2) or with a revoked session → 401
    sid = payload.get("sid")
    if not sid:
        raise _not_authenticated("Sesión no válida. Inicia sesión de nuevo.")
    session_uid = sessions.user_from_session(sid)
    if session_uid is None:
        raise _not_authenticated("Sesión cerrada o vencida. Inicia sesión de nuevo.")

    # F13: the user's organization is not known yet (system mode, only this row)
    with system_session() as db:
        user = db.execute(
            text("""
            SELECT u.id, u.username, u.email, u.role_id, u.is_active,
                   u.must_change_password,
                   u.organization_id, o.is_active AS organization_active
            FROM users u
            JOIN organizations o ON o.id = u.organization_id
            WHERE u.username = :u
        """),
            {"u": username},
        ).fetchone()

    if not user or not user.is_active or user.id != session_uid:
        raise _not_authenticated("Usuario inactivo o no existe")
    if not user.organization_active:
        raise _not_authenticated("La organización del usuario está desactivada")

    # From here on, every transaction of the request is limited to their organization
    rls.pin(rls.for_organization(user.organization_id, user.id))

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role_id": user.role_id,
        "sid": sid,
        "must_change_password": bool(user.must_change_password),
        "organization_id": user.organization_id,
    }


async def get_current_user(request: Request) -> dict[str, Any]:
    """
    Authenticated user of the request (httpOnly cookie or Authorization: Bearer).

    Raises:
        HTTPException 401: no token, invalid/expired token, revoked session, inactive user or the key
            of a service account, which only works where the route asks for one (E0c).
        HTTPException 503: Redis is not available (the session cannot be checked).
    """
    if service_key_from_request(request):
        raise _not_authenticated("Una clave de cuenta de servicio no sirve en esta ruta; aquí se entra con usuario")
    return user_from_token(token_from_request(request))


def user_from_websocket(websocket: WebSocket) -> dict[str, Any]:
    """
    User of a WebSocket. Only the httpOnly cookie is read: a token in the query
    string ends up in the proxy and server logs.
    """
    return user_from_token(_without_prefix(websocket.cookies.get(ACCESS_COOKIE)))


def user_role(user_id: int) -> str | None:
    with task_session() as db:
        return db.execute(
            text("""
            SELECT r.name FROM roles r
            JOIN users u ON u.role_id = r.id
            WHERE u.id = :uid
        """),
            {"uid": user_id},
        ).scalar()


def single_organization_install() -> bool:
    """True if the installation has a single organization (every counter is theirs)."""
    with system_session() as db:
        return db.execute(text("SELECT aq_single_org()")).scalar() is not None


def accounts_only_in(values: list[str], organization_id: int) -> set[str]:
    """
    Of the given usernames or emails (lowercase), those that belong **only** to the organization.

    Queried in system mode to see other organizations' accounts too: if the same text is one
    organization's username and another's email, the counter is shared and neither sees it.
    """
    if not values:
        return set()
    with system_session() as db:
        rows = db.execute(
            text("""
                SELECT v.value
                  FROM unnest(CAST(:valores AS text[])) AS v(value)
                  JOIN users u ON lower(u.username) = v.value OR lower(u.email) = v.value
                 GROUP BY v.value
                HAVING bool_and(u.organization_id = :org)
            """),
            {"valores": values, "org": organization_id},
        )
        return set(rows.scalars())


def current_role(db: Session, user_id: int) -> str | None:
    """
    The user's role if they may still use the platform; None if not (S0, P1-03).

    For long connections (WebSocket): the account and its organization are still active and no
    initial password is waiting to be changed.
    """
    return db.execute(
        text("""
        SELECT r.name FROM users u
        JOIN roles r ON r.id = u.role_id
        JOIN organizations o ON o.id = u.organization_id
        WHERE u.id = :uid AND u.is_active AND o.is_active AND NOT COALESCE(u.must_change_password, FALSE)
    """),
        {"uid": user_id},
    ).scalar()


# F27b: with the initial password set by an admin, the API only allows seeing the profile, changing the password, and
# checking or closing the session.
INITIAL_PASSWORD_PATHS = ("/auth/me", "/auth/change-password", "/auth/session")


def require_role(allowed_roles: list):
    """
    Factory of RBAC (Role-Based Access Control) dependencies.

    Usage:
        @router.get("/recurso")
        def resource(current_user: dict = Depends(require_role(["admin", "ingeniero"]))):
            ...

    Args:
        allowed_roles: role names from the `roles` table (see ALL_ROLES).

    Returns:
        Callable: dependency that returns the user with `role_name`.

    Raises:
        HTTPException 401: no valid session (through get_current_user).
        HTTPException 403: the user's role is not in `allowed_roles`.
    """
    USED_ROLES.update(allowed_roles)

    async def role_checker(request: Request, user: dict = Depends(get_current_user)):
        """Checks that the user has one of the allowed roles."""
        if user.get("must_change_password") and not request.url.path.endswith(INITIAL_PASSWORD_PATHS):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Debe cambiar la contraseña inicial antes de continuar",
                headers={"X-Must-Change-Password": "1"},
            )
        role_name = user_role(user["id"])
        if not role_name:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=f"Rol no encontrado para usuario {user['id']}"
            )
        if role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Acceso denegado. Rol '{role_name}' no autorizado. Se requieren roles: {allowed_roles}",
            )
        return {**user, "role_name": role_name}

    # The cross-cutting test of F2 reads each route's roles from this attribute
    setattr(role_checker, "roles_permitidos", list(allowed_roles))  # noqa: B010
    return role_checker
