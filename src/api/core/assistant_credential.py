# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Signed credential with which the ``agents`` worker tells ``/mcp/`` who is asking (E3a, ADR 0021).

- **It cannot be forged:** HMAC-SHA-256 with a key derived from ``SECRET_KEY``, which only the processes of the
  platform have. A service account knows its ``aqs_…`` key and nothing else, so it cannot impersonate anyone.
- **It only works here:** the key is not the one of the user sessions and the audience is ``aquality-mcp``. It does not
  open any route of the API, and a user session does not open ``/mcp/``.
- **It is short-lived and tied to one execution:** it is issued for each HTTP request, lasts ``TTL_S`` and carries
  the organization, the person and the execution. The server also requires that execution to be running, and to be of
  that person, in the database: when the question ends, or is deleted, the credential stops working.
- **It does not say the role.** The role, and whether the person is still active, are read from the database in every call.

It is never stored: neither in the database, nor in Celery, nor in the logs.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException, Request, status
from sqlalchemy import text

from api.core import access_log, rls, sessions
from api.core.database import task_session
from api.core.security import ALGORITHM, SECRET_KEY, current_role

PREFIX = "aqp_"
TTL_S = 60
AUDIENCE = "aquality-mcp"
ISSUER = "aquality-assistant"
_KEY = hmac.new(SECRET_KEY.encode("utf-8"), b"aquality/assistant/mcp/v1", hashlib.sha256).digest()


@dataclass(frozen=True)
class Identity:
    """Who the credential says is asking, and in which execution."""

    organization_id: int
    user_id: int
    execution_id: str


@dataclass(frozen=True)
class Person(Identity):
    """Identity already checked against the database, with the role the person has right now."""

    role: str


def issue(identity: Identity) -> str:
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": str(identity.user_id),
        "org": identity.organization_id,
        "exe": identity.execution_id,
        "iat": now,
        "exp": now + timedelta(seconds=TTL_S),
    }
    return PREFIX + jwt.encode(claims, _KEY, algorithm=ALGORITHM)


def read(token: str) -> Identity:
    """Identity of a credential with a good signature, audience and date. ``jwt.PyJWTError`` or ``ValueError`` if not."""
    claims = jwt.decode(
        token.removeprefix(PREFIX),
        _KEY,
        algorithms=[ALGORITHM],
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": ["iss", "aud", "sub", "org", "exe", "iat", "exp"]},
    )
    return Identity(int(claims["org"]), int(claims["sub"]), str(uuid.UUID(claims["exe"])))


def current_person(identity: Identity) -> Person | None:
    """The person with their current role, if they are still active and that execution is theirs and is running."""
    context = rls.for_organization(identity.organization_id, identity.user_id)
    with rls.context(context), task_session() as db:
        # Row-level security leaves only the executions of this person in this organization
        running = db.execute(
            text("SELECT 1 FROM assistant_messages WHERE id = CAST(:e AS uuid) AND status = 'en_curso'"),
            {"e": identity.execution_id},
        ).scalar()
        role = current_role(db, identity.user_id) if running else None
    if role is None:
        return None
    return Person(identity.organization_id, identity.user_id, identity.execution_id, role)


def _reject() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail="Credencial del asistente inválida o vencida",
        headers={"WWW-Authenticate": "Bearer"},
    )


def authenticate(request: Request, token: str) -> Person:
    """Person of the credential, or 401 (429 after twenty forged ones from the same IP). Outside the event loop."""
    try:
        identity = read(token)
    except jwt.ExpiredSignatureError as exc:  # authentic but late: it is not an attack
        raise _reject() from exc
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        ip = access_log.ip_of(request) or "desconocida"
        wait = sessions.service_lockout(ip)
        if wait:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Demasiados intentos con credenciales inválidas. Intente más tarde.",
                headers={"Retry-After": str(wait)},
            ) from exc
        sessions.record_service_failure(ip)
        if sessions.first_in_window(f"asistente:{ip}"):
            access_log.register(access_log.ASSISTANT_CREDENTIAL_REJECTED, request=request, success=False)
        raise _reject() from exc
    person = current_person(identity)
    if person is None:
        raise _reject()
    return person
