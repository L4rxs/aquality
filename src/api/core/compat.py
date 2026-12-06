# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Alias obsoletos del renombre ``municipio`` → ``red`` (F13, ADR 0005).

Durante una versión la API sigue aceptando los nombres anteriores y responde con la
cabecera ``Deprecation: true`` y un ``Link`` a la ruta nueva:

- la ruta ``/api/v1/municipios/…`` se atiende como ``/api/v1/redes/…``;
- los parámetros de consulta ``municipio_id`` → ``red_id``, ``municipio_codigo`` y
  ``municipio`` → ``red_codigo`` (si el nombre nuevo no viene también).

Es un *middleware* ASGI puro: reescribe la petición antes del enrutado, así que
los routers solo conocen los nombres nuevos. Son los únicos usos de ``municipio``
que quedan en ``src/`` (criterio de F13); se retiran en la versión siguiente.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qsl, urlencode

RUTA_OBSOLETA = "/api/v1/municipios"
RUTA_NUEVA = "/api/v1/redes"
PARAMETROS_OBSOLETOS = {
    "municipio_id": "red_id",
    "municipio_codigo": "red_codigo",
    "municipio": "red_codigo",
}


def traducir(path: str, query: str) -> tuple[str, str, bool]:
    """Devuelve la ruta y la consulta con los nombres nuevos y si se usó algún alias."""
    usado = False
    if path == RUTA_OBSOLETA or path.startswith(RUTA_OBSOLETA + "/"):
        path = RUTA_NUEVA + path[len(RUTA_OBSOLETA) :]
        usado = True
    if query:
        pares = parse_qsl(query, keep_blank_values=True)
        nombres = {k for k, _ in pares}
        nuevos: list[tuple[str, str]] = []
        for k, v in pares:
            destino = PARAMETROS_OBSOLETOS.get(k)
            if destino is not None:
                usado = True
                if destino in nombres:
                    continue  # manda el nombre nuevo
                nombres.add(destino)
                k = destino
            nuevos.append((k, v))
        if usado:
            query = urlencode(nuevos)
    return path, query, usado


class AliasObsoletos:
    """Middleware ASGI que traduce los alias y marca la respuesta como obsoleta."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        path, query, usado = traducir(scope["path"], scope.get("query_string", b"").decode("latin-1"))
        if not usado:
            await self.app(scope, receive, send)
            return
        scope = {**scope, "path": path, "raw_path": path.encode(), "query_string": query.encode("latin-1")}

        async def enviar(mensaje: dict[str, Any]) -> None:
            if mensaje["type"] == "http.response.start":
                cabeceras = list(mensaje.get("headers", []))
                cabeceras.append((b"deprecation", b"true"))
                cabeceras.append((b"link", f'<{path}>; rel="successor-version"'.encode()))
                mensaje = {**mensaje, "headers": cabeceras}
            await send(mensaje)

        await self.app(scope, receive, enviar)
