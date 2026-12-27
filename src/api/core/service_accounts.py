# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Authentication of other systems with the key of a service account (E0c, G-E0-37).

- The key travels in ``Authorization: Bearer aqs_…``. It is random (256 bits), so it is looked up by
  its SHA-256, which is all the database has.
- The request is limited to the organization of the account, without a user: it sees every network of
  that organization and can never do what asks for a person (``require_role`` needs a session).
- Twenty rejected keys from one IP in 15 minutes answer 429 until the window ends. A missing scope
  does not count: the key is good.

A route accepts a key only if it asks for it here. Everywhere else
`api.core.security.get_current_user` answers 401.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from api.core import access_log, rls, sessions
from api.core.database import system_session
from api.core.security import SERVICE_KEY_PREFIX, get_current_user, require_role, service_key_from_request

WRITE_TELEMETRY = "telemetria:escribir"
READ_TOOLS = "herramientas:leer"
COMPUTE_TOOLS = "herramientas:calcular"
SCOPES = (WRITE_TELEMETRY, READ_TOOLS, COMPUTE_TOOLS)

# How much of the key is kept in the clear, to tell one from another in the list
VISIBLE_CHARACTERS = 12

# Reason of the access log → message for whoever has the key. Only who presents the real key learns more than
# "inválida", so nothing is revealed by guessing.
_REJECTIONS = {
    "desconocida": "Clave de cuenta de servicio inválida",
    "revocada": "La clave de la cuenta de servicio fue revocada",
    "vencida": "La clave de la cuenta de servicio venció",
    "organizacion_inactiva": "La organización de la cuenta de servicio está desactivada",
}


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def generate_key() -> tuple[str, str, str]:
    """New key, its SHA-256 and the start that stays visible."""
    key = SERVICE_KEY_PREFIX + secrets.token_urlsafe(32)
    return key, fingerprint(key), key[:VISIBLE_CHARACTERS]


def _find(key: str) -> dict[str, Any] | None:
    """Account of the key with its status, and the use noted at most once a minute if it is valid."""
    with system_session() as db:  # its organization is not known yet: only this row is read
        row = (
            db.execute(
                text("""
                    SELECT a.id, a.organization_id, a.name, a.scopes,
                           CASE WHEN a.revoked_at IS NOT NULL THEN 'revocada'
                                WHEN a.expires_at <= now() THEN 'vencida'
                                WHEN NOT o.is_active THEN 'organizacion_inactiva'
                                ELSE 'vigente' END AS status,
                           a.last_used_at IS NULL OR a.last_used_at < now() - interval '1 minute' AS note_use
                      FROM service_accounts a
                      JOIN organizations o ON o.id = a.organization_id
                     WHERE a.token_sha256 = :h
                """),
                {"h": fingerprint(key)},
            )
            .mappings()
            .first()
        )
        if row is None:
            return None
        if row["status"] == "vigente" and row["note_use"]:
            db.execute(text("UPDATE service_accounts SET last_used_at = now() WHERE id = :i"), {"i": row["id"]})
            db.commit()
        return {k: row[k] for k in ("id", "organization_id", "name", "scopes", "status")}


def _log_rejection(request: Request, reason: str, account: dict[str, Any] | None = None) -> None:
    access_log.register(
        access_log.SERVICE_ACCOUNT_REJECTED,
        request=request,
        success=False,
        organization_id=account["organization_id"] if account else None,
        detail={"motivo": reason, **({"cuenta_servicio_id": account["id"]} if account else {})},
    )


def authenticate(request: Request, key: str, scope: str) -> dict[str, Any]:
    """
    Account of the key, or 401, 403 or 429. It waits for the database and Redis: outside the event loop.
    """
    ip = access_log.ip_of(request) or "desconocida"
    wait = sessions.service_lockout(ip)
    if wait:
        if sessions.first_in_window(f"bloqueo:{ip}"):
            _log_rejection(request, "demasiados_intentos")
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos con claves de cuenta de servicio inválidas. Intente más tarde.",
            headers={"Retry-After": str(wait)},
        )
    account = _find(key)
    reason = account["status"] if account else "desconocida"
    if account is None or reason != "vigente":
        sessions.record_service_failure(ip)
        _log_rejection(request, reason, account)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, detail=_REJECTIONS[reason], headers={"WWW-Authenticate": "Bearer"}
        )
    if scope not in account["scopes"]:
        if sessions.first_in_window(f"alcance:{account['id']}:{scope}"):
            _log_rejection(request, "sin_alcance", account)
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, detail=f"La cuenta de servicio no tiene el alcance «{scope}» que pide esta ruta"
        )
    return account


def user_or_service_account(roles: list[str], scope: str) -> Callable[[Request], Awaitable[dict[str, Any]]]:
    """Dependency: a user with one of ``roles``, as with ``require_role``, or a service account with ``scope``."""
    if scope not in SCOPES:
        raise ValueError(f"Alcance desconocido: {scope}")
    by_role = require_role(roles)

    # Asynchronous, like get_current_user, so that the organization reaches the synchronous endpoints
    async def checker(request: Request) -> dict[str, Any]:
        key = service_key_from_request(request)
        if key is None:
            return await by_role(request, await get_current_user(request))
        # In a thread: writing down a rejection can wait up to 5 s for the lock of the access log, and
        # in the event loop that would stop every other request of the process.
        account = await run_in_threadpool(authenticate, request, key, scope)
        # Here and not in the thread, whose context is a copy: the rest of the request is limited to
        # the organization of the account.
        rls.pin(rls.for_organization(account["organization_id"], service_account_id=account["id"]))
        return account

    # The cross-cutting test of F2 reads each route's roles from this attribute
    setattr(checker, "roles_permitidos", list(roles))  # noqa: B010
    return checker
