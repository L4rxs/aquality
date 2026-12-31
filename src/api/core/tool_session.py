# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Organization-scoped database session helper for tools and the chained agent ledger (E2a).

Lives in ``api.core`` alongside ``database.py`` and ``access_log.py`` so services under
``api.services`` never import ``api.core.database`` directly (F10b).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

from api.core import rls
from api.core.database import system_session, task_session


@contextmanager
def organization_session(
    organization_id: int,
    *,
    user_id: int | None = None,
    service_account_id: int | None = None,
) -> Iterator[Session]:
    """Opens a dedicated ``task_session`` pinned to the given organization's RLS context.

    Without an explicit actor it keeps the one of the current context (set by ``ToolRegistry.invoke``):
    a user limited to some networks (``user_networks``) must stay limited inside the tool.
    """
    current = rls.current()
    if user_id is None and service_account_id is None and current.organization_id == int(organization_id):
        user_id, service_account_id = current.user_id, current.service_account_id
    ctx = rls.for_organization(organization_id, user_id=user_id, service_account_id=service_account_id)
    with rls.context(ctx), task_session() as db:
        yield db


@contextmanager
def ledger_system_session() -> Iterator[Session]:
    """Opens a system-mode session exclusively for ``agent_ledger.verify`` (reads ``aq_agent_ledger_heads``)."""
    with system_session() as db:
        yield db
