# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Access of long connections (WebSocket) to a network's data (S0, P1-03).

An HTTP request checks the session, the role and the network every time; a WebSocket can
last hours, so here they are checked when it opens (`authorize`) and again on each message
(`query`). These functions are synchronous (Redis and PostgreSQL): the router calls them
with ``asyncio.to_thread``.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import Any

from fastapi import HTTPException, WebSocket
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls, sessions
from api.core.database import task_session
from api.core.security import current_role, user_from_websocket, user_role


def _context(user: dict[str, Any]) -> AbstractContextManager[rls.Context]:
    return rls.context(rls.for_organization(user["organizacion_id"], user["id"]))


def _visible_network(db: Session, network_id: int) -> bool:
    """True if the network exists in the current context (RLS hides those of other organizations)."""
    return db.execute(text("SELECT 1 FROM networks WHERE id = :r"), {"r": network_id}).first() is not None


def authorize(websocket: WebSocket, roles: Sequence[str], network_id: int) -> dict[str, Any]:
    """
    User allowed to follow the network; otherwise an HTTPException with the reason.

    Applies the same as the HTTP routes: live session (401), initial password already changed
    and allowed role (403), and a network of their organization and list (404, without saying
    whether it exists).
    """
    user = user_from_websocket(websocket)
    if user["debe_cambiar_password"]:
        raise HTTPException(status_code=403, detail="Debe cambiar la contraseña inicial antes de continuar")
    if user_role(user["id"]) not in roles:
        raise HTTPException(status_code=403, detail="Tu rol no tiene acceso a estos datos")
    with _context(user), task_session() as db:
        if not _visible_network(db, network_id):
            raise HTTPException(status_code=404, detail="Red no encontrada")
    return user


def run_query(
    user: dict[str, Any],
    roles: Sequence[str],
    network_id: int,
    query: Callable[[Session, int], dict[str, Any]],
) -> dict[str, Any] | None:
    """
    Result of ``query(db, network_id)``; None if the user lost access and the socket must close.

    Logging out, changing the password, deactivating the account or the organization, changing
    the role or removing the network all cut the stream. The database session is short: no pool
    connection is held while the WebSocket is open.
    """
    if sessions.user_from_session(user["sid"]) != user["id"]:
        return None
    with _context(user), task_session() as db:
        if current_role(db, user["id"]) not in roles or not _visible_network(db, network_id):
            return None
        return query(db, network_id)
