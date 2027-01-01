# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Valkey-backed rate limiting and ASGI guard middleware for the internal MCP server (E2b, G-MCP-07).

Production runs ``uvicorn --workers 2``, so an in-memory counter cannot enforce the per-account
limit consistently across processes. Every valid authenticated MCP request increments an atomic
counter in Valkey/Redis (``INCR`` + ``EXPIRE``); if Valkey is unavailable, the guard fails closed
with HTTP 503.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import redis
from fastapi import HTTPException, status
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from api.core import sessions
from api.mcp.auth import (
    pop_pending_error,
    reset_current_request,
    reset_pending_error,
    set_current_request,
    set_pending_error,
)
from core.config import settings

logger = logging.getLogger(__name__)

RATE_WINDOW_SECONDS = 60

# Atomic fixed-window counter in Valkey/Redis: sets TTL on first increment (or if missing).
_LUA_RATE_LIMIT = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
  ttl = tonumber(ARGV[1])
end
return {n, ttl}
"""


def _rate_key(service_account_id: int) -> str:
    return f"{sessions.PREFIX}:mcp:rate:{int(service_account_id)}"


def check_rate_limit(service_account_id: int, *, max_calls_per_minute: int | None = None) -> None:
    """Increments the per-service-account MCP counter in Valkey; raises 429 or 503.

    Must run outside the asyncio event loop (``anyio.to_thread.run_sync``).
    """
    _count_call(_rate_key(service_account_id), "esta cuenta de servicio", max_calls_per_minute)


def check_person_rate_limit(user_id: int, *, max_calls_per_minute: int | None = None) -> None:
    """The same limit for a person who uses the assistant, with their own counter (E3a)."""
    _count_call(f"{sessions.PREFIX}:mcp:rate:persona:{int(user_id)}", "esta persona", max_calls_per_minute)


def _count_call(key: str, subject: str, max_calls_per_minute: int | None) -> None:
    limit = int(max_calls_per_minute if max_calls_per_minute is not None else settings.mcp_calls_per_minute)
    try:
        raw_count, raw_ttl = sessions.redis_client().eval(_LUA_RATE_LIMIT, 1, key, RATE_WINDOW_SECONDS)
    except redis.RedisError as exc:
        logger.error("Valkey/Redis no disponible para el límite de tasa MCP: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El servicio de control de tasa MCP no está disponible. Intente más tarde.",
        ) from exc

    count = int(raw_count)
    ttl = max(int(raw_ttl), 1)
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Se superó el límite de {limit} llamadas MCP por minuto para {subject}.",
            headers={"Retry-After": str(ttl)},
        )


def reset_rate_limit(service_account_id: int) -> None:
    """Deletes the MCP rate-limit key for one service account (useful in tests)."""
    sessions.redis_client().delete(_rate_key(service_account_id))


class McpGuardMiddleware:
    """ASGI wrapper in front of the mounted MCP app.

    1. Binds the current Starlette ``Request`` (headers + client IP) into a ``ContextVar`` so
       ``ServiceAccountTokenVerifier`` can delegate directly to ``api.core.service_accounts.authenticate``
       without losing IP lockout or access-log auditing.
    2. Translates ``HTTPException`` (403 insufficient scope, 429 lockout/rate limit with
       ``Retry-After``, 503 Valkey unavailable) raised during authentication/rate-limiting into
       clean JSON HTTP responses.
    3. Answers 405 to anything but POST: the server is stateless and offers no event stream.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Stateless server: a GET would open an event stream that never sends anything nor ends.
        if scope["method"] != "POST":
            await _send_http_exception(
                send,
                HTTPException(
                    status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
                    detail="El servidor MCP solo admite POST.",
                    headers={"Allow": "POST"},
                ),
            )
            return

        req_token = set_current_request(Request(scope))
        err_token = set_pending_error(None)
        swapped = False

        async def _guarded_send(message: Any) -> None:
            nonlocal swapped
            if message["type"] == "http.response.start":
                pending = pop_pending_error()
                if pending is not None:
                    swapped = True
                    await _send_http_exception(send, pending)
                    return
            if swapped:
                return
            await send(message)

        try:
            await self.app(scope, receive, _guarded_send)
        except HTTPException as exc:
            if not swapped:
                await _send_http_exception(send, exc)
        finally:
            reset_pending_error(err_token)
            reset_current_request(req_token)


async def _send_http_exception(send: Send, exc: HTTPException) -> None:
    if exc.status_code == status.HTTP_403_FORBIDDEN:
        error_code = "insufficient_scope"
    elif exc.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
        error_code = "rate_limit_exceeded"
    elif exc.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
        error_code = "service_unavailable"
    elif exc.status_code == status.HTTP_405_METHOD_NOT_ALLOWED:
        error_code = "method_not_allowed"
    else:
        error_code = "request_rejected"

    body: dict[str, Any] = {
        "error": error_code,
        "error_description": str(exc.detail),
    }
    body_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")

    headers: list[tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body_bytes)).encode("ascii")),
    ]
    if exc.headers:
        for header_name, header_value in exc.headers.items():
            headers.append((header_name.lower().encode("latin-1"), str(header_value).encode("latin-1")))
    if exc.status_code == status.HTTP_403_FORBIDDEN and not any(k == b"www-authenticate" for k, _ in headers):
        www_auth = 'Bearer error="insufficient_scope", error_description="Required scope: herramientas:leer"'
        headers.append((b"www-authenticate", www_auth.encode("latin-1")))

    await send({"type": "http.response.start", "status": exc.status_code, "headers": headers})
    await send({"type": "http.response.body", "body": body_bytes})
