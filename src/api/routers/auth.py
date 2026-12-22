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

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from api.core import rls
from api.core.errores import ErrorDeDominio
from api.core.problemas import problema
from api.core.security import (
    COOKIE_ACCESO,
    COOKIE_REFRESH,
    RUTA_COOKIE_REFRESH,
    TODOS_LOS_ROLES,
    require_role,
    token_de_request,
)
from api.deps import get_db
from api.schemas.autenticacion import ChangePasswordRequest, DesbloqueoRequest, TokenResponse, UserResponse
from api.services import autenticacion as svc
from api.services import teselas
from core.config import settings

router = APIRouter(prefix="/auth", tags=["Autenticación"])


def _atributos_cookie() -> tuple[bool, Literal["strict", "lax"]]:
    """``Secure`` y ``SameSite`` de las cookies de sesión según el entorno."""
    produccion = settings.app_env == "production"
    return produccion, "strict" if produccion else "lax"


def _fijar_cookies(response: Response, tokens: dict[str, Any]) -> None:
    """Acceso y refresh en cookies httpOnly. El refresh solo viaja a /api/v1/auth."""
    produccion, samesite = _atributos_cookie()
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
    """
    Borra las dos cookies de sesión en el navegador.

    Mismo nombre, ruta y atributos con que se fijaron (``Secure``, ``HttpOnly``,
    ``SameSite``): un navegador puede ignorar el borrado de una cookie
    ``Secure`` si llega sin esos atributos.
    """
    seguro, samesite = _atributos_cookie()
    response.delete_cookie(COOKIE_ACCESO, path="/", secure=seguro, httponly=True, samesite=samesite)
    response.delete_cookie(COOKIE_REFRESH, path=RUTA_COOKIE_REFRESH, secure=seguro, httponly=True, samesite=samesite)


# =============================================================================
# ENDPOINTS PÚBLICOS (login) y de sesión (cookie de refresh)
# =============================================================================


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
) -> TokenResponse:
    """
    Autentica al usuario, abre una sesión y fija las cookies httpOnly.

    - 401 si las credenciales son incorrectas o el usuario está inactivo.
    - 429 con `Retry-After` (segundos) cuando la IP o el usuario acumulan
      `LOGIN_MAX_FALLOS` (10) intentos fallidos. El bloqueo dura
      `LOGIN_BLOQUEO_MINUTOS` (15) y aplica aunque la contraseña sea correcta.

    Body (application/x-www-form-urlencoded): username=...&password=...
    """
    # F13: el login ocurre antes de conocer la organización (modo sistema; solo lee ese usuario)
    with rls.contexto(rls.SISTEMA):
        usuario, tokens = svc.iniciar_sesion(db, request, form_data.username, form_data.password)
    _fijar_cookies(response, tokens)
    return TokenResponse(
        access_token=tokens["access_token"],
        token_type="bearer",
        expires_in=tokens["expires_in"],
        user_info={
            "id": usuario["id"],
            "username": usuario["username"],
            "email": usuario.get("email"),
            "rol_id": usuario["rol_id"],
            "rol_nombre": usuario.get("rol_nombre", "desconocido"),
            "debe_cambiar_password": bool(usuario.get("debe_cambiar_password")),
        },
    )


@router.post("/refresh", status_code=status.HTTP_200_OK, response_model=None)
def renovar_sesion(
    request: Request, response: Response, db: Session = Depends(get_db)
) -> dict[str, Any] | JSONResponse:
    """
    Renueva el token de acceso con el refresh de la cookie httpOnly y lo rota.

    Se autentica con la cookie `refresh_token` (no con el token de acceso, que
    puede estar vencido). 401 si no hay refresh, si venció, si la sesión fue
    revocada o si el refresh ya se había usado (en ese caso se revoca la
    sesión completa: indica que alguien copió la cookie).

    El 401 borra las dos cookies en el navegador (F10b). Antes el borrado se
    hacía sobre la respuesta de éxito, que se descartaba al lanzar el error,
    así que la cookie inválida seguía viajando en cada intento.
    """
    try:
        with rls.contexto(rls.SISTEMA):  # F13: la cookie de refresh dice quién es
            tokens = svc.renovar(db, request, request.cookies.get(COOKIE_REFRESH))
    except ErrorDeDominio as exc:
        error = problema(request, exc.status, exc.detalle, headers=exc.headers, **exc.extra)
        _borrar_cookies(error)
        return error
    _fijar_cookies(response, tokens)
    return {"access_token": tokens["access_token"], "token_type": "bearer", "expires_in": tokens["expires_in"]}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def cerrar_sesion(request: Request, response: Response) -> Response:
    """
    Revoca la sesión en Redis y borra las cookies. Desde ese momento el token
    de acceso y el refresh de esa sesión responden 401.

    Identifica la sesión por el token de acceso o, si ya venció, por el
    refresh. 401 si no hay ninguna sesión que cerrar.
    """
    with rls.contexto(rls.SISTEMA):
        svc.cerrar_sesion(request, token_de_request(request), request.cookies.get(COOKIE_REFRESH))
    _borrar_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/sesion", status_code=status.HTTP_204_NO_CONTENT)
def verificar_sesion(current_user: dict = Depends(require_role(TODOS_LOS_ROLES))) -> Response:
    """
    204 si la petición trae una sesión válida; 401 si no.

    Lo usa Caddy (`forward_auth`) antes de entregar cada tesela de Martin en
    `/tiles`: sin sesión no hay teselas de la red.
    """
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/teselas", status_code=status.HTTP_204_NO_CONTENT)
def autorizar_teselas(
    request: Request,
    current_user: dict[str, Any] = Depends(require_role(TODOS_LOS_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    """
    204 si la tesela pedida es de una red visible para el usuario; 401/403 si no (F13).

    Caddy la llama (``forward_auth``) antes de pasar a Martin cada petición de
    ``/tiles``; Martin no puede fijar la organización por petición, así que el
    aislamiento entre organizaciones de las teselas se decide aquí, con la URI
    original que Caddy envía en ``X-Forwarded-Uri``.
    """
    teselas.autorizar(db, current_user, request.headers.get("X-Forwarded-Uri", ""))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserResponse)
def get_perfil_actual(
    current_user: dict = Depends(require_role(TODOS_LOS_ROLES)), db: Session = Depends(get_db)
) -> UserResponse:
    """
    Perfil del usuario autenticado (sin el hash de la contraseña), con el
    nombre de su rol. 401 sin sesión válida.
    """
    return UserResponse(**svc.perfil(db, current_user["id"]))


# =============================================================================
# ENDPOINTS PROTEGIDOS (Requieren auth + rol específico)
# =============================================================================


@router.post("/cambiar-password", status_code=status.HTTP_200_OK, response_model=None)
def cambiar_password(
    request: ChangePasswordRequest,
    http_request: Request,
    current_user: dict = Depends(require_role(TODOS_LOS_ROLES)),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Cambia la contraseña del usuario autenticado. 400 si la actual no coincide.

    Las demás sesiones del usuario quedan revocadas (401 desde ya); la sesión
    desde la que se cambió la contraseña sigue abierta.
    """
    return svc.cambiar_password(db, http_request, current_user, request.current_password, request.new_password)


# Bloqueos de login (F6): ver y levantar desde la interfaz, solo admin


@router.get("/bloqueos", response_model=None)
def listar_bloqueos(current_user: dict = Depends(require_role(["admin"]))) -> dict[str, Any]:
    """
    Contadores de intentos fallidos de login vigentes, por IP y por usuario
    (Redis). `bloqueado` indica que alcanzó el máximo y responde 429 hasta que
    venza `segundos_restantes` o un admin lo levante. Solo `admin`. Si la
    instalación tiene varias organizaciones, solo las cuentas de la propia
    (`ip_visibles` es false).
    """
    return svc.bloqueos(current_user)


@router.post("/bloqueos/desbloquear", response_model=None)
def desbloquear_login(
    body: DesbloqueoRequest,
    request: Request,
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """
    Levanta el bloqueo (borra el contador) de una IP o de un usuario. Queda en
    `bitacora_accesos` (`login_desbloqueado`) con quién, a quién y cuántos
    fallos tenía. 404 si no había contador o la cuenta es de otra organización;
    403 para una IP si hay varias organizaciones. Solo `admin`.
    """
    return svc.desbloquear(request, current_user, body.tipo, body.valor)


@router.get("/accesos", response_model=None)
def listar_accesos(
    limite: int = Query(100, ge=1, le=1000),
    accion: str | None = Query(None, max_length=60),
    usuario_id: int | None = Query(None),
    current_user: dict = Depends(require_role(["admin"])),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Bitácora de inicios de sesión y acciones sensibles, la más reciente primero. Solo `admin`."""
    return svc.accesos(db, limite, accion, usuario_id)
