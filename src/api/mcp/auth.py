# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Bearer authentication for the internal MCP server (E2b, G-MCP-04; people since E3a).

The MCP SDK's ``TokenVerifier.verify_token(token)`` only receives the raw Bearer token string,
without the HTTP ``Request`` or client IP. To reuse ``api.core.service_accounts.authenticate``
without losing IP lockout (20 failures / 15 min) or ``access_logs`` auditing, the outer ASGI
middleware (``McpGuardMiddleware``) binds ``Request(scope)`` into a ``ContextVar`` for the
duration of each HTTP call, and ``ServiceAccountTokenVerifier`` runs ``authenticate(...)`` plus
Valkey per-account rate limiting inside a worker thread (never blocking the event loop).

User sessions (cookies or normal JWTs) are never accepted on ``/mcp/``. A person arrives only through the assistant, with
the signed credential of `api.core.assistant_credential` (E3a, ADR 0021): the server learns who asks and in which execution,
and reads their role from the database in every request.
"""

from __future__ import annotations

import contextvars
from typing import Any

import anyio
from fastapi import HTTPException, Request, status

from api.core import assistant_credential
from api.core.service_accounts import COMPUTE_TOOLS, READ_TOOLS, authenticate
from mcp.server.auth.provider import AccessToken, TokenVerifier

_current_request: contextvars.ContextVar[Request | None] = contextvars.ContextVar(
    "aq_mcp_current_request", default=None
)
_pending_error: contextvars.ContextVar[HTTPException | None] = contextvars.ContextVar(
    "aq_mcp_pending_error", default=None
)


def set_current_request(request: Request) -> contextvars.Token[Request | None]:
    return _current_request.set(request)


def reset_current_request(token: contextvars.Token[Request | None]) -> None:
    _current_request.reset(token)


def get_current_request() -> Request | None:
    return _current_request.get()


def set_pending_error(exc: HTTPException | None) -> contextvars.Token[HTTPException | None]:
    return _pending_error.set(exc)


def reset_pending_error(token: contextvars.Token[HTTPException | None]) -> None:
    _pending_error.reset(token)


def pop_pending_error() -> HTTPException | None:
    exc = _pending_error.get()
    if exc is not None:
        _pending_error.set(None)
    return exc


class ServiceAccountTokenVerifier(TokenVerifier):
    """Validates ``aqs_…`` service-account keys and the ``aqp_…`` credential of a person who uses the assistant."""

    def __init__(self, *, max_calls_per_minute: int | None = None) -> None:
        self._max_calls_per_minute = max_calls_per_minute

    async def verify_token(self, token: str) -> AccessToken | None:
        request = get_current_request()
        if request is None or not token:
            return None

        try:
            if token.startswith(assistant_credential.PREFIX):
                person = await anyio.to_thread.run_sync(self._authenticate_person, request, token)
                # The scopes only open the door: what this person may use is decided by their role in every call
                return AccessToken(
                    token=token,
                    client_id=f"person:{person.user_id}",
                    scopes=[READ_TOOLS, COMPUTE_TOOLS],
                    claims={
                        "organization_id": person.organization_id,
                        "user_id": person.user_id,
                        "execution_id": person.execution_id,
                        "role": person.role,
                    },
                )
            account = await anyio.to_thread.run_sync(self._authenticate_and_rate_limit, request, token)
        except HTTPException as exc:
            # 401 -> let RequireAuthMiddleware emit standard 401 WWW-Authenticate.
            # 403 / 429 / 503 -> pass out-of-band to McpGuardMiddleware so Starlette's inner
            # ServerErrorMiddleware never turns them into 500 Internal Server Error.
            if exc.status_code != status.HTTP_401_UNAUTHORIZED:
                _pending_error.set(exc)
            return None

        return AccessToken(
            token=token,
            client_id=f"service_account:{account['id']}",
            scopes=list(account["scopes"]),
            claims={
                "organization_id": int(account["organization_id"]),
                "service_account_id": int(account["id"]),
            },
        )

    def _authenticate_person(self, request: Request, token: str) -> assistant_credential.Person:
        from api.mcp.rate_limit import check_person_rate_limit

        person = assistant_credential.authenticate(request, token)
        check_person_rate_limit(person.user_id, max_calls_per_minute=self._max_calls_per_minute)
        return person

    def _authenticate_and_rate_limit(self, request: Request, token: str) -> dict[str, Any]:
        from api.mcp.rate_limit import check_rate_limit

        account = authenticate(request, token, READ_TOOLS)
        check_rate_limit(int(account["id"]), max_calls_per_minute=self._max_calls_per_minute)
        return account
