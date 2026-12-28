# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Organization context for PostgreSQL Row-Level Security (F13, ADR 0016).

Every transaction of the platform starts by setting, with ``set_config(..., true)`` (local
to the transaction, so it never leaks into the next request that reuses the pooled
connection), one of three modes:

- **organization:** ``role = aquality_rls`` (no BYPASSRLS), ``app.org_id`` and
  ``app.user_id``. The policies only let rows of that organization be read and written
  (and only of the networks in ``user_networks``, if the user has such a list).
- **system:** ``role = aquality_system`` (E0c2, ADR 0020). It sees every organization
  through the ``aq_system`` policy of each table, and owns nothing: it cannot change the
  schema, the permissions or the access log. Only for ``init``, the scheduled beat tasks
  that go through every organization and the lookups made before the organization is known
  (login, session, public verification of a document by its fingerprint, visit plan link by
  its token), which return only their own data.
- **closed:** ``role = aquality_rls`` without an organization: zero rows and no writes. It
  is the default in the API and the workers: if some path forgot to set the context, it
  fails closed.

The user that connects (``aquality_app_login``) has no permission of its own, so a query
outside these modes fails. The migrations and the backups connect as the owner, with an
engine without this module (`scripts.migrations.owner_url`).

Where it is set:

- **API:** `api.core.security.user_from_token` sets the organization of the authenticated
  user (``get_current_user`` is asynchronous, so the ``ContextVar`` reaches the
  synchronous endpoints, which Starlette runs with a copy of the context). For another
  system, `api.core.service_accounts` sets the organization of its key, without a user, and
  ``app.service_account_id`` (E0c, H-E5-03).
- **Celery:** `core.tracked_task` copies the context into the headers of every published
  task and restores it in the worker; beat tasks run in system mode.
- **Scripts and ``init``:** `use_defaults(SYSTEM)`.

The map tiles go through here too since E0b (`api.services.tiles`).
"""

from __future__ import annotations

import contextvars
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Connection, Engine

logger = logging.getLogger(__name__)

RLS_ROLE = "aquality_rls"
SYSTEM_ROLE = "aquality_system"


@dataclass(frozen=True)
class Context:
    """Access mode of a transaction."""

    mode: str  # "organizacion" | "sistema" | "cerrado"
    organization_id: int | None = None
    user_id: int | None = None
    service_account_id: int | None = None

    def headers(self) -> dict[str, Any]:
        """Celery headers that carry this context."""
        return {
            "aq_modo": self.mode,
            "aq_organizacion_id": self.organization_id,
            "aq_usuario_id": self.user_id,
            "aq_cuenta_servicio_id": self.service_account_id,
        }


SYSTEM = Context("sistema")
CLOSED = Context("cerrado")


def for_organization(
    organization_id: int, user_id: int | None = None, service_account_id: int | None = None
) -> Context:
    """Context of an organization, and of the user (for their list of networks) or the service account."""
    return Context(
        "organizacion",
        int(organization_id),
        int(user_id) if user_id is not None else None,
        int(service_account_id) if service_account_id is not None else None,
    )


def from_headers(headers: dict[str, Any] | None) -> Context | None:
    """Context that travelled in a task's headers; None if there is none."""
    if not headers:
        return None
    mode = headers.get("aq_modo")
    if mode == "organizacion" and headers.get("aq_organizacion_id") is not None:
        return for_organization(
            headers["aq_organizacion_id"], headers.get("aq_usuario_id"), headers.get("aq_cuenta_servicio_id")
        )
    if mode == "sistema":
        return SYSTEM
    return None


def _initial_default() -> Context:
    value = os.getenv("RLS_POR_DEFECTO", "cerrado").strip().lower()
    return SYSTEM if value == "sistema" else CLOSED


_defaults: Context = _initial_default()
_current: contextvars.ContextVar[Context | None] = contextvars.ContextVar("aq_contexto_rls", default=None)


def use_defaults(context: Context) -> None:
    """Mode of the transactions without an explicit context in this process."""
    global _defaults
    _defaults = context


def current() -> Context:
    """Current context (the explicit one or the process's)."""
    return _current.get() or _defaults


def pin(context: Context) -> contextvars.Token[Context | None]:
    """Sets the context until it is reset (or until the asynchronous task ends)."""
    return _current.set(context)


def reset_password_for(token: contextvars.Token[Context | None]) -> None:
    _current.reset(token)


@contextmanager
def context(c: Context) -> Iterator[Context]:
    """Block with an explicit context: ``with rls.context(rls.SYSTEM): ...``."""
    token = _current.set(c)
    try:
        yield c
    finally:
        _current.reset(token)


@lru_cache(maxsize=1)
def initial_organization() -> int | None:
    """Id of the organization that inherited the data (and storage keys) from before F13."""
    from sqlalchemy import text

    from api.core.database import system_session

    with system_session() as db:
        return db.execute(text("SELECT id FROM organizations WHERE is_initial")).scalar()


def current_organization() -> int | None:
    """Organization of the current context (None in system or closed mode)."""
    c = current()
    return c.organization_id if c.mode == "organizacion" else None


_SQL = (
    "SELECT set_config('role', %(role)s, true), "
    "set_config('app.org_id', %(org)s, true), "
    "set_config('app.user_id', %(usu)s, true), "
    "set_config('app.service_account_id', %(srv)s, true)"
)


def apply(dbapi_connection: Any, c: Context) -> None:
    """Sets the context in the current transaction of a psycopg connection."""
    if c.mode == "sistema":
        params = {"role": SYSTEM_ROLE, "org": "", "usu": "", "srv": ""}
    else:
        params = {
            "role": RLS_ROLE,
            "org": str(c.organization_id) if c.mode == "organizacion" else "",
            "usu": str(c.user_id) if c.user_id is not None else "",
            "srv": str(c.service_account_id) if c.service_account_id is not None else "",
        }
    with dbapi_connection.cursor() as cur:
        cur.execute(_SQL, params)


def install(engine: Engine) -> None:
    """Sets the current context at the start of every engine transaction."""

    @event.listens_for(engine, "begin")
    def _on_start(conn: Connection) -> None:
        apply(conn.connection.dbapi_connection, current())
