# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Deprecated aliases of the ``municipio`` → ``red`` rename (F13, ADR 0005).

For one version the API still accepts the previous names and answers with the header
``Deprecation: true`` and a ``Link`` to the new route:

- the route ``/api/v1/municipios/…`` is served as ``/api/v1/redes/…``;
- the query parameters ``municipio_id`` → ``red_id``, ``municipio_codigo`` and
  ``municipio`` → ``red_codigo`` (unless the new name is also present).

It is a pure ASGI middleware: it rewrites the request before routing, so the routers only
know the new names. These are the only uses of ``municipio`` left in ``src/`` (F13
criterion); they are removed in the next version.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qsl, urlencode

DEPRECATED_PATH = "/api/v1/municipios"
NEW_PATH = "/api/v1/redes"
DEPRECATED_PARAMETERS = {
    "municipio_id": "red_id",
    "municipio_codigo": "red_codigo",
    "municipio": "red_codigo",
}


def translate(path: str, query: str) -> tuple[str, str, bool]:
    """Returns the path and the query with the new names, and whether any alias was used."""
    is_used = False
    if path == DEPRECATED_PATH or path.startswith(DEPRECATED_PATH + "/"):
        path = NEW_PATH + path[len(DEPRECATED_PATH) :]
        is_used = True
    if query:
        pairs = parse_qsl(query, keep_blank_values=True)
        names = {k for k, _ in pairs}
        new_items: list[tuple[str, str]] = []
        for k, v in pairs:
            destination = DEPRECATED_PARAMETERS.get(k)
            if destination is not None:
                is_used = True
                if destination in names:
                    continue  # the new name wins
                names.add(destination)
                k = destination
            new_items.append((k, v))
        if is_used:
            query = urlencode(new_items)
    return path, query, is_used


class DeprecatedAliases:
    """ASGI middleware that translates the aliases and marks the response as deprecated."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        path, query, is_used = translate(scope["path"], scope.get("query_string", b"").decode("latin-1"))
        if not is_used:
            await self.app(scope, receive, send)
            return
        scope = {**scope, "path": path, "raw_path": path.encode(), "query_string": query.encode("latin-1")}

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"deprecation", b"true"))
                headers.append((b"link", f'<{path}>; rel="successor-version"'.encode()))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
