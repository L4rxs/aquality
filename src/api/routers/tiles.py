# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Vector tiles of the map (E0b, ADR 0019).

- GET /api/v1/tiles/{source}/{z}/{x}/{y}  → MVT of a network or of the user's organization

The browser asks for ``/tiles/…`` and Caddy sends it here.
"""

import hashlib
from functools import partial
from typing import Any

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Depends, Path, Query, Request, Response
from sqlalchemy.orm import Session

from api.core.security import ALL_ROLES, require_role
from api.deps import get_db
from api.services import tiles

router = APIRouter(prefix="/tiles", tags=["Teselas"])

MEDIA_TYPE = "application/vnd.mapbox-vector-tile"

# `private`: no shared cache stores a tile of an organization. `no-cache`: the browser may keep it, but asks the API
# before showing it again; whoever opens another session on the same computer gets a 401 or a 403, not the stored tile.
CACHE_CONTROL = "private, no-cache"

# Each tile takes a database connection. With this many at once per process, the rest of the pool (20 + 10) and of the
# threads stays free for the other screens; the tiles over the limit wait their turn without holding either.
MAX_CONCURRENT_TILES = 8
_limiter = CapacityLimiter(MAX_CONCURRENT_TILES)


def _etag(content: bytes) -> str:
    # Weak: Caddy compresses the tile, so the bytes on the wire are not these
    return f'W/"{hashlib.sha256(content).hexdigest()[:32]}"'


@router.get(
    "/{source}/{z}/{x}/{y}",
    summary="Tesela vectorial del mapa",
    response_class=Response,
    responses={
        200: {"content": {MEDIA_TYPE: {}}, "description": "Tesela MVT; vacía si no hay elementos en esa zona"},
        304: {"description": "La tesela no cambió desde la que ya tiene el navegador"},
    },
)
async def get_tile(
    request: Request,
    source: str,
    z: int = Path(ge=0, le=tiles.MAX_ZOOM),
    x: int = Path(ge=0),
    y: int = Path(ge=0),
    network: list[str] | None = Query(None, description="Id de una red visible para el usuario"),
    org: list[str] | None = Query(None, description="Id de la organización del usuario (todas sus redes)"),
    all_pipes: str | None = Query(None, alias="all", description="1: todas las tuberías también en zoom bajo"),
    current_user: dict[str, Any] = Depends(require_role(ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    """
    Tesela MVT de `mvt_network_nodes` o `mvt_network_pipes`, de una red (`network`) o de
    todas las redes de la organización del usuario (`org`).

    401 sin sesión; 403 si la fuente no se publica o la red no es visible para el usuario;
    422 si la posición no existe. Otros parámetros, como la versión `v`, se ignoran.
    """
    scope = tiles.scope_from_query(network, org)
    content = await to_thread.run_sync(
        partial(tiles.get_tile, db, current_user, source, z, x, y, scope, all_pipes == "1"), limiter=_limiter
    )
    headers = {"Cache-Control": CACHE_CONTROL, "ETag": _etag(content)}
    if headers["ETag"] in [tag.strip() for tag in request.headers.get("If-None-Match", "").split(",")]:
        return Response(status_code=304, headers=headers)
    return Response(content, media_type=MEDIA_TYPE, headers=headers)
