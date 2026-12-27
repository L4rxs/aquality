# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Vector tiles of the map, served by the API (E0b, ADR 0019).

Two independent barriers keep each organization's tiles apart:

1. `authorize` answers a readable 403: a tile needs ``network=<id>`` of a network visible to the
   user (those of their organization, or their list in ``user_networks``) or ``org=<id>`` of their
   own organization, the latter only if the user's list is not limited.
2. `render` runs the SQL function in the RLS context of the session (`api.core.rls`). The
   functions are ``SECURITY INVOKER``: if the first barrier failed, the tile would come out empty.

Only the functions in `FUNCTIONS` can be requested; their names never come from the URL.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls
from api.core.errors import DomainError

MAX_ZOOM = 22
FUNCTIONS = frozenset({"mvt_network_nodes", "mvt_network_pipes"})
_SQL = {
    name: text(f"SELECT {name}(:z, :x, :y, CAST(:query AS JSON))")  # noqa: S608 - names from the closed list above
    for name in FUNCTIONS
}


@dataclass(frozen=True)
class TileScope:
    """What the tile asks for: one network or every network of an organization."""

    network: int | None = None
    org: int | None = None


def _whole_number(values: list[str] | None) -> int | None:
    if not values or len(values) != 1:
        return None
    try:
        return int(values[0])
    except ValueError:
        return None


def scope_from_query(network: list[str] | None, org: list[str] | None) -> TileScope:
    """Reads ``?network=`` and ``?org=``. A repeated or non-numeric value counts as missing."""
    return TileScope(network=_whole_number(network), org=_whole_number(org))


def check_position(z: int, x: int, y: int) -> None:
    """Raises 422 if the tile does not exist in the Web Mercator grid."""
    if not 0 <= z <= MAX_ZOOM:
        raise DomainError(422, f"El nivel de zoom de la tesela debe estar entre 0 y {MAX_ZOOM}")
    if not (0 <= x < 2**z and 0 <= y < 2**z):
        raise DomainError(422, f"La posición de la tesela está fuera del mapa en el nivel de zoom {z}")


def authorize(db: Session, user: dict[str, Any], source: str, scope: TileScope) -> None:
    """Raises 403 if the source is not published or the user cannot see what the tile asks for."""
    if source not in FUNCTIONS:
        raise DomainError(403, "Fuente de teselas no permitida")
    if scope.network is not None:
        # The session is already in the context of the user's organization (RLS)
        visible_networks = set(db.execute(text("SELECT unnest(aq_visible_networks())")).scalars())
        if scope.network in visible_networks:
            return
        raise DomainError(403, "La red pedida no es de su organización")
    if scope.org is not None and scope.org == rls.current_organization():
        limited = db.execute(
            text("SELECT EXISTS (SELECT 1 FROM user_networks WHERE user_id = :u)"), {"u": user["id"]}
        ).scalar()
        if not limited:
            return
    raise DomainError(403, "Las teselas necesitan una red o la organización del usuario")


def render(db: Session, source: str, z: int, x: int, y: int, scope: TileScope, all_pipes: bool = False) -> bytes:
    """MVT bytes of the tile, only with the rows RLS lets the session see (empty if none)."""
    query: dict[str, str] = {}
    if scope.network is not None:
        query["network"] = str(scope.network)
    elif scope.org is not None:
        query["org"] = str(scope.org)
    if all_pipes:
        query["all"] = "1"
    tile = db.execute(_SQL[source], {"z": z, "x": x, "y": y, "query": json.dumps(query)}).scalar()
    return bytes(tile or b"")


def get_tile(
    db: Session, user: dict[str, Any], source: str, z: int, x: int, y: int, scope: TileScope, all_pipes: bool = False
) -> bytes:
    """
    Checks the position and the permission, and returns the tile.

    It closes the session before returning, so the connection goes back to the pool in this same
    thread and not when the server gets to finish the request: a fast pan asks for dozens of tiles.
    """
    try:
        check_position(z, x, y)
        authorize(db, user, source, scope)
        return render(db, source, z, x, y, scope, all_pipes)
    finally:
        db.close()
