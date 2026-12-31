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
from api.core.database import task_session


@contextmanager
def organization_session(
    organization_id: int,
    *,
    user_id: int | None = None,
    service_account_id: int | None = None,
) -> Iterator[Session]:
    """Opens a dedicated ``task_session`` pinned to the given organization's RLS context."""
    ctx = rls.for_organization(organization_id, user_id=user_id, service_account_id=service_account_id)
    with rls.context(ctx), task_session() as db:
        yield db
