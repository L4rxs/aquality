# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Authorization of Martin's tiles by organization (F13, ADR 0016).

Martin serves the tiles with its own connection and cannot set the organization of each
request, so it does not go through RLS. Caddy asks the API first (``forward_auth`` against
``/api/v1/auth/tiles``) with the original URI, and the decision is made here:

- only the functions ``mvt_network_nodes`` and ``mvt_network_pipes`` are published; the views of
  all networks (``mvt_nodes``, ``mvt_pipes``) are no longer in Martin's configuration and
  are rejected here;
- a tile (``/<function>/{z}/{x}/{y}``) needs ``network=<id>`` of a network visible to the user
  (those of their organization, or their list in ``user_networks``) or ``org=<id>`` of their
  own organization (view of all its networks), the latter only if the user's list is not
  limited;
- the TileJSON of those functions, ``/catalog`` and ``/health`` carry no data of any network
  and are let through.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls
from api.core.errors import DomainError

FUNCTIONS = frozenset({"mvt_network_nodes", "mvt_network_pipes"})
NO_DATA = frozenset({"catalog", "health"})


def _whole_number(values: list[str] | None) -> int | None:
    if not values or len(values) != 1:
        return None
    try:
        return int(values[0])
    except ValueError:
        return None


def authorize(db: Session, user: dict[str, Any], uri: str) -> None:
    """Raises 403 if Martin's URI is not from a network visible to the user."""
    parts = urlsplit(uri or "")
    segments = [s for s in parts.path.split("/") if s]
    if segments and segments[0] == "tiles":
        segments = segments[1:]
    if not segments:
        raise DomainError(403, "Fuente de teselas no permitida")
    source = segments[0]
    if source in NO_DATA and len(segments) == 1:
        return
    if source not in FUNCTIONS:
        raise DomainError(403, "Fuente de teselas no permitida")
    if len(segments) == 1:  # TileJSON: describes the source, carries no geometries
        return
    query = parse_qs(parts.query)
    network = _whole_number(query.get("network"))
    org = _whole_number(query.get("org"))
    # The session is already in the context of the user's organization (RLS)
    visible_items = set(db.execute(text("SELECT unnest(aq_visible_networks())")).scalars())
    if network is not None:
        if network in visible_items:
            return
        raise DomainError(403, "La red pedida no es de su organización")
    if org is not None and org == rls.current_organization():
        clamped = db.execute(
            text("SELECT EXISTS (SELECT 1 FROM user_networks WHERE user_id = :u)"), {"u": user["id"]}
        ).scalar()
        if not clamped:
            return
    raise DomainError(403, "Las teselas necesitan una red o la organización del usuario")
