# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sesiones y límite de intentos de login, guardados en Redis (F2).

Por qué en Redis y no en memoria:
  - la API corre con varios procesos (uvicorn --workers) y varias réplicas;
    un contador en memoria es por proceso y se reinicia con cada despliegue;
  - revocar una sesión (cerrar sesión, cambiar contraseña) debe valer para
    todos los procesos al mismo tiempo.

Modelo de sesión:
  - cada login crea una sesión `sid` con un refresh vigente (`jti`);
  - el token de acceso (30 min) lleva el `sid`: si la sesión ya no existe en
    Redis, el token se rechaza con 401 aunque su firma y su `exp` sean válidos;
  - el refresh es rotativo: cada uso entrega un `jti` nuevo y el anterior deja
    de servir. Presentar un refresh ya usado se trata como robo y revoca la
    sesión completa.

Si Redis no responde, la autenticación falla cerrada (503): no se acepta una
sesión que no se puede verificar.
"""

from __future__ import annotations

import logging
import secrets
import time

import redis
from fastapi import HTTPException, status

from core.config import settings

logger = logging.getLogger(__name__)

PREFIJO = "aq"
ACCESO_MINUTOS = settings.access_token_minutos
REFRESH_SEGUNDOS = settings.refresh_token_dias * 24 * 3600
LOGIN_MAX_FALLOS = settings.login_max_fallos
LOGIN_BLOQUEO_SEGUNDOS = settings.login_bloqueo_minutos * 60

_cliente: redis.Redis | None = None


def cliente_redis() -> redis.Redis:
    global _cliente
    if _cliente is None:
        _cliente = redis.Redis.from_url(
            settings.redis_url,
            socket_timeout=2,
            socket_connect_timeout=2,
            decode_responses=True,
        )
    return _cliente


def _servicio_no_disponible(exc: Exception) -> HTTPException:
    logger.error("Redis no disponible para sesiones: %s", exc)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="El servicio de sesiones no está disponible. Intenta de nuevo en unos minutos.",
    )


# =============================================================================
# Sesiones
# =============================================================================


def _clave_sesion(sid: str) -> str:
    return f"{PREFIJO}:sesion:{sid}"


def _clave_sesiones_usuario(usuario_id: int) -> str:
    return f"{PREFIJO}:sesiones_usuario:{usuario_id}"


def crear_sesion(usuario_id: int) -> tuple[str, str]:
    """Registra una sesión nueva y devuelve (sid, jti del refresh vigente)."""
    sid = secrets.token_urlsafe(18)
    jti = secrets.token_urlsafe(18)
    try:
        pipe = cliente_redis().pipeline()
        pipe.hset(
            _clave_sesion(sid),
            mapping={
                "usuario_id": usuario_id,
                "refresh_jti": jti,
                "creada": int(time.time()),
            },
        )
        pipe.expire(_clave_sesion(sid), REFRESH_SEGUNDOS)
        pipe.sadd(_clave_sesiones_usuario(usuario_id), sid)
        pipe.expire(_clave_sesiones_usuario(usuario_id), REFRESH_SEGUNDOS)
        pipe.execute()
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
    return sid, jti


def usuario_de_sesion(sid: str) -> int | None:
    """Id del usuario dueño de la sesión, o None si no existe o fue revocada."""
    try:
        valor = cliente_redis().hget(_clave_sesion(sid), "usuario_id")
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
    return int(valor) if valor is not None else None


# Rotación atómica del refresh:
#   1  → el jti presentado era el vigente; se reemplaza por el nuevo
#   -1 → la sesión existe pero el jti ya se había usado: se revoca la sesión
#   0  → la sesión no existe (expirada o revocada)
_LUA_ROTAR = """
local actual = redis.call('HGET', KEYS[1], 'refresh_jti')
if not actual then return 0 end
if actual == ARGV[1] then
  redis.call('HSET', KEYS[1], 'refresh_jti', ARGV[2])
  redis.call('EXPIRE', KEYS[1], ARGV[3])
  return 1
end
redis.call('DEL', KEYS[1])
return -1
"""


def rotar_refresh(sid: str, jti_presentado: str) -> tuple[int, str | None]:
    """Devuelve (resultado, jti nuevo). Ver `_LUA_ROTAR` para los resultados."""
    nuevo = secrets.token_urlsafe(18)
    try:
        r = int(cliente_redis().eval(_LUA_ROTAR, 1, _clave_sesion(sid), jti_presentado, nuevo, REFRESH_SEGUNDOS))
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
    return r, (nuevo if r == 1 else None)


def revocar_sesion(sid: str) -> None:
    try:
        cli = cliente_redis()
        uid = cli.hget(_clave_sesion(sid), "usuario_id")
        cli.delete(_clave_sesion(sid))
        if uid is not None:
            cli.srem(_clave_sesiones_usuario(int(uid)), sid)
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc


def revocar_sesiones_usuario(usuario_id: int, excepto: str | None = None) -> int:
    """Revoca todas las sesiones del usuario (p. ej. al cambiar la contraseña)."""
    try:
        cli = cliente_redis()
        sids = [s for s in cli.smembers(_clave_sesiones_usuario(usuario_id)) if s != excepto]
        if sids:
            cli.delete(*[_clave_sesion(s) for s in sids])
            cli.srem(_clave_sesiones_usuario(usuario_id), *sids)
        return len(sids)
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc


# =============================================================================
# Límite de intentos de login (por IP y por usuario, contadores separados)
# =============================================================================


def _clave_fallos_ip(ip: str) -> str:
    return f"{PREFIJO}:login:fallos:ip:{ip}"


def _clave_fallos_usuario(usuario: str) -> str:
    return f"{PREFIJO}:login:fallos:usuario:{usuario.strip().lower()}"


# Suma un fallo. La ventana empieza con el primer fallo; al llegar al máximo
# el bloqueo dura LOGIN_BLOQUEO_SEGUNDOS completos desde ese intento.
_LUA_FALLO = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[2]) end
if n == tonumber(ARGV[1]) then
  redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return {n, redis.call('TTL', KEYS[1])}
"""


def _segundos_bloqueo(clave: str) -> int:
    cli = cliente_redis()
    n = cli.get(clave)
    if n is None or int(n) < LOGIN_MAX_FALLOS:
        return 0
    ttl = cli.ttl(clave)
    return max(int(ttl), 1)


def bloqueo_login(ip: str, usuario: str) -> int:
    """Segundos que faltan de bloqueo para esta IP o este usuario (0 = libre)."""
    try:
        return max(_segundos_bloqueo(_clave_fallos_ip(ip)), _segundos_bloqueo(_clave_fallos_usuario(usuario)))
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc


def registrar_fallo_login(ip: str, usuario: str) -> int:
    """Cuenta un intento fallido. Devuelve los segundos de bloqueo (0 si aún no)."""
    bloqueo = 0
    try:
        for clave in (_clave_fallos_ip(ip), _clave_fallos_usuario(usuario)):
            n, ttl = cliente_redis().eval(_LUA_FALLO, 1, clave, LOGIN_MAX_FALLOS, LOGIN_BLOQUEO_SEGUNDOS)
            if int(n) >= LOGIN_MAX_FALLOS:
                bloqueo = max(bloqueo, max(int(ttl), 1))
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
    return bloqueo


# Un login correcto descuenta un fallo de la IP (F6): detrás de un NAT
# compartido (una alcaldía), los fallos de varias personas ya no se acumulan
# sin límite. Un contador ya bloqueado no se toca (el bloqueo se cumple o lo
# levanta un admin); al llegar a 0 se borra.
_LUA_DESCONTAR = """
local n = tonumber(redis.call('GET', KEYS[1]) or '0')
if n <= 0 or n >= tonumber(ARGV[1]) then return n end
if n == 1 then redis.call('DEL', KEYS[1]) return 0 end
return redis.call('DECR', KEYS[1])
"""


def descontar_fallo_ip(ip: str) -> int:
    """Tras un login correcto, descuenta un fallo del contador de la IP. Devuelve el contador."""
    try:
        return int(cliente_redis().eval(_LUA_DESCONTAR, 1, _clave_fallos_ip(ip), LOGIN_MAX_FALLOS))
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc


def contadores_login() -> list[dict]:
    """Contadores de fallos vigentes (por IP y por usuario), con su estado de bloqueo."""
    prefijo = f"{PREFIJO}:login:fallos:"
    filas = []
    try:
        cli = cliente_redis()
        for clave in cli.scan_iter(match=prefijo + "*", count=500):
            clave = clave.decode() if isinstance(clave, bytes) else clave
            tipo, _, valor = clave[len(prefijo) :].partition(":")
            if tipo not in ("ip", "usuario"):
                continue
            n = cli.get(clave)
            if n is None:
                continue
            ttl = cli.ttl(clave)
            filas.append(
                {
                    "tipo": tipo,
                    "valor": valor,
                    "fallos": int(n),
                    "maximo": LOGIN_MAX_FALLOS,
                    "bloqueado": int(n) >= LOGIN_MAX_FALLOS,
                    "segundos_restantes": max(int(ttl), 0),
                }
            )
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
    return sorted(filas, key=lambda f: (not f["bloqueado"], f["tipo"], f["valor"]))


def desbloquear_login(tipo: str, valor: str) -> int | None:
    """
    Borra el contador de una IP o de un usuario. Devuelve los fallos que tenía (None si no había).

    Los contadores son de toda la instalación: a qué organización pertenecen y quién puede
    levantarlos lo decide ``api.services.autenticacion`` (S0, P0-02).
    """
    clave = _clave_fallos_ip(valor) if tipo == "ip" else _clave_fallos_usuario(valor)
    try:
        cli = cliente_redis()
        n = cli.get(clave)
        cli.delete(clave)
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
    return int(n) if n is not None else None


def limpiar_fallos_usuario(usuario: str) -> None:
    """Tras un login correcto se limpia el contador del usuario (no el de la IP)."""
    try:
        cliente_redis().delete(_clave_fallos_usuario(usuario))
    except redis.RedisError as exc:
        raise _servicio_no_disponible(exc) from exc
