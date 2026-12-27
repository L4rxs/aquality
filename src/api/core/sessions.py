# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sessions and login attempt limit, stored in Redis (F2).

Why Redis and not memory:
  - the API runs with several processes (uvicorn --workers) and several replicas; an
    in-memory counter is per process and restarts with each deployment;
  - revoking a session (logout, password change) must apply to every process at once.

Session model:
  - each login creates a session `sid` with a current refresh token (`jti`);
  - the access token (30 min) carries the `sid`: if the session no longer exists in Redis,
    the token is rejected with 401 even if its signature and `exp` are valid;
  - the refresh token rotates: each use gives a new `jti` and the previous one stops
    working. Presenting a used refresh token is treated as theft and revokes the whole
    session.

If Redis does not answer, authentication fails closed (503): a session that cannot be
checked is not accepted.
"""

from __future__ import annotations

import logging
import secrets
import time

import redis
from fastapi import HTTPException, status

from core.config import settings

logger = logging.getLogger(__name__)

PREFIX = "aq"
ACCESS_MINUTES = settings.access_token_minutos
REFRESH_SECONDS = settings.refresh_token_dias * 24 * 3600
LOGIN_MAX_FAILURES = settings.login_max_fallos
LOGIN_LOCKOUT_SECONDS = settings.login_bloqueo_minutos * 60

_client: redis.Redis | None = None


def redis_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(
            settings.redis_url,
            socket_timeout=2,
            socket_connect_timeout=2,
            decode_responses=True,
        )
    return _client


def _service_unavailable(exc: Exception) -> HTTPException:
    logger.error("Redis no disponible para sesiones: %s", exc)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="El servicio de sesiones no está disponible. Intenta de nuevo en unos minutos.",
    )


# =============================================================================
# Sesiones
# =============================================================================


def _session_key(sid: str) -> str:
    return f"{PREFIX}:sesion:{sid}"


def _user_sessions_key(user_id: int) -> str:
    return f"{PREFIX}:sesiones_usuario:{user_id}"


def create_session(user_id: int) -> tuple[str, str]:
    """Registers a new session and returns (sid, jti of the current refresh token)."""
    sid = secrets.token_urlsafe(18)
    jti = secrets.token_urlsafe(18)
    try:
        pipe = redis_client().pipeline()
        pipe.hset(
            _session_key(sid),
            mapping={
                "usuario_id": user_id,
                "refresh_jti": jti,
                "creada": int(time.time()),
            },
        )
        pipe.expire(_session_key(sid), REFRESH_SECONDS)
        pipe.sadd(_user_sessions_key(user_id), sid)
        pipe.expire(_user_sessions_key(user_id), REFRESH_SECONDS)
        pipe.execute()
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
    return sid, jti


def user_from_session(sid: str) -> int | None:
    """Id of the user who owns the session, or None if it does not exist or was revoked."""
    try:
        value = redis_client().hget(_session_key(sid), "usuario_id")
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
    return int(value) if value is not None else None


# Atomic rotation of the refresh token:
#   1  → the presented jti was the current one; it is replaced by the new one
#   -1 → the session exists but the jti had already been used: the session is revoked
#   0  → the session does not exist (expired or revoked)
_LUA_ROTATE = """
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


def rotate_refresh(sid: str, presented_jti: str) -> tuple[int, str | None]:
    """Returns (result, new jti). See `_LUA_ROTATE` for the results."""
    new_item = secrets.token_urlsafe(18)
    try:
        r = int(redis_client().eval(_LUA_ROTATE, 1, _session_key(sid), presented_jti, new_item, REFRESH_SECONDS))
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
    return r, (new_item if r == 1 else None)


def revoke_session(sid: str) -> None:
    try:
        cli = redis_client()
        uid = cli.hget(_session_key(sid), "usuario_id")
        cli.delete(_session_key(sid))
        if uid is not None:
            cli.srem(_user_sessions_key(int(uid)), sid)
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


def revoke_user_sessions(user_id: int, except_id: str | None = None) -> int:
    """Revokes every session of the user (e.g. when the password changes)."""
    try:
        cli = redis_client()
        sids = [s for s in cli.smembers(_user_sessions_key(user_id)) if s != except_id]
        if sids:
            cli.delete(*[_session_key(s) for s in sids])
            cli.srem(_user_sessions_key(user_id), *sids)
        return len(sids)
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


# =============================================================================
# Login attempt limit (by IP and by user, separate counters)
# =============================================================================


def _ip_failures_key(ip: str) -> str:
    return f"{PREFIX}:login:fallos:ip:{ip}"


def _user_failures_key(user: str) -> str:
    return f"{PREFIX}:login:fallos:usuario:{user.strip().lower()}"


# Adds a failure. The window starts with the first failure; on reaching the maximum, the lockout lasts the full
# LOGIN_LOCKOUT_SECONDS from that attempt.
_LUA_FAILURE = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[2]) end
if n == tonumber(ARGV[1]) then
  redis.call('EXPIRE', KEYS[1], ARGV[2])
end
return {n, redis.call('TTL', KEYS[1])}
"""


def _lockout_seconds(key: str, maximum: int = LOGIN_MAX_FAILURES) -> int:
    cli = redis_client()
    n = cli.get(key)
    if n is None or int(n) < maximum:
        return 0
    ttl = cli.ttl(key)
    return max(int(ttl), 1)


def login_lockout(ip: str, user: str) -> int:
    """Seconds of lockout left for this IP or this user (0 = free)."""
    try:
        return max(_lockout_seconds(_ip_failures_key(ip)), _lockout_seconds(_user_failures_key(user)))
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


def record_login_failure(ip: str, user: str) -> int:
    """Counts a failed attempt. Returns the seconds of lockout (0 if not locked yet)."""
    lockout = 0
    try:
        for key in (_ip_failures_key(ip), _user_failures_key(user)):
            n, ttl = redis_client().eval(_LUA_FAILURE, 1, key, LOGIN_MAX_FAILURES, LOGIN_LOCKOUT_SECONDS)
            if int(n) >= LOGIN_MAX_FAILURES:
                lockout = max(lockout, max(int(ttl), 1))
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
    return lockout


# A successful login takes one failure off the IP (F6): behind a shared NAT (a town hall), the failures of several
# people no longer pile up without limit. A counter that is already locked is not touched (the lockout runs out or an
# admin lifts it); at 0 it is deleted.
_LUA_DISCOUNT = """
local n = tonumber(redis.call('GET', KEYS[1]) or '0')
if n <= 0 or n >= tonumber(ARGV[1]) then return n end
if n == 1 then redis.call('DEL', KEYS[1]) return 0 end
return redis.call('DECR', KEYS[1])
"""


def discount_ip_failure(ip: str) -> int:
    """After a successful login, takes one failure off the IP's counter. Returns the counter."""
    try:
        return int(redis_client().eval(_LUA_DISCOUNT, 1, _ip_failures_key(ip), LOGIN_MAX_FAILURES))
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


def login_counters() -> list[dict]:
    """Current failure counters (by IP and by user), with their lockout status."""
    prefix = f"{PREFIX}:login:fallos:"
    rows = []
    try:
        cli = redis_client()
        for key in cli.scan_iter(match=prefix + "*", count=500):
            key = key.decode() if isinstance(key, bytes) else key
            kind, _, value = key[len(prefix) :].partition(":")
            if kind not in ("ip", "usuario"):
                continue
            n = cli.get(key)
            if n is None:
                continue
            ttl = cli.ttl(key)
            rows.append(
                {
                    "type": kind,
                    "value": value,
                    "failures": int(n),
                    "maximum": LOGIN_MAX_FAILURES,
                    "is_locked": int(n) >= LOGIN_MAX_FAILURES,
                    "remaining_seconds": max(int(ttl), 0),
                }
            )
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
    return sorted(rows, key=lambda f: (not f["is_locked"], f["type"], f["value"]))


def unlock_login(kind: str, value: str) -> int | None:
    """
    Deletes the counter of an IP or a user. Returns its failures (None if there were none).

    The counters belong to the whole installation: ``api.services.authentication`` decides
    which organization they belong to and who may lift them (S0, P0-02).
    """
    key = _ip_failures_key(value) if kind == "ip" else _user_failures_key(value)
    try:
        cli = redis_client()
        n = cli.get(key)
        cli.delete(key)
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
    return int(n) if n is not None else None


def clear_user_failures(user: str) -> None:
    """After a successful login the user's counter is cleared (not the IP's)."""
    try:
        redis_client().delete(_user_failures_key(user))
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


# =============================================================================
# Failure limit of the service account keys, by IP (E0c, G-E0-37)
# =============================================================================

SERVICE_MAX_FAILURES = 20
SERVICE_WINDOW_SECONDS = 15 * 60


def _service_failures_key(ip: str) -> str:
    return f"{PREFIX}:servicio:fallos:ip:{ip}"


def service_lockout(ip: str) -> int:
    """Seconds this IP must wait before presenting a service key again (0 = free)."""
    try:
        return _lockout_seconds(_service_failures_key(ip), SERVICE_MAX_FAILURES)
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


def record_service_failure(ip: str) -> None:
    """Counts a rejected service key of this IP."""
    try:
        redis_client().eval(_LUA_FAILURE, 1, _service_failures_key(ip), SERVICE_MAX_FAILURES, SERVICE_WINDOW_SECONDS)
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc


def first_in_window(topic: str) -> bool:
    """True once per window for each topic: a system that insists does not fill the access log."""
    try:
        return bool(redis_client().set(f"{PREFIX}:servicio:aviso:{topic}", 1, nx=True, ex=SERVICE_WINDOW_SECONDS))
    except redis.RedisError as exc:
        raise _service_unavailable(exc) from exc
