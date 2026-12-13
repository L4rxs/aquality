"""Spike MCP: construye un MCPServer (mcp 2.3.0) a partir del RegistroHerramientas.

Cada herramienta se publica con:
- esquema de entrada plano (campos del modelo Pydantic de entrada),
- salida estructurada = modelo Pydantic de salida (outputSchema),
- annotations (readOnlyHint/idempotentHint/openWorldHint) y _meta con versión, nivel y alcance,
- comprobación de alcance de la cuenta de servicio, contexto de organización (simulacro de
  api.core.rls), tiempo máximo, tamaño máximo de salida, inspección de datos personales y
  un gancho para el registro encadenado (REG).
"""

from __future__ import annotations

import contextvars
import inspect
import json
import time
from collections.abc import Callable
from typing import Annotated, Any

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import Field, ValidationError

from .base import DefinicionHerramienta, RegistroHerramientas, sha256_canon, valores_sospechosos

# Simulacro de api.core.rls._actual (ContextVar real del repo: src/api/core/rls.py)
ORG_ACTUAL: contextvars.ContextVar[int | None] = contextvars.ContextVar("aq_contexto_rls_spike", default=None)

TIEMPO_MAX_SINCRONA_S = 30.0


def _parametros(d: DefinicionHerramienta) -> list[inspect.Parameter]:
    ps = []
    for nombre, f in d.entrada.model_fields.items():
        anot = Annotated[f.annotation, *f.metadata, Field(description=f.description)] if f.description else (
            Annotated[f.annotation, *f.metadata] if f.metadata else f.annotation
        )
        defecto = inspect.Parameter.empty if f.is_required() else f.default
        ps.append(inspect.Parameter(nombre, inspect.Parameter.KEYWORD_ONLY, default=defecto, annotation=anot))
    return ps


def _envolver(d: DefinicionHerramienta, al_registrar: Callable[[dict[str, Any]], None] | None):
    async def herramienta(**kwargs: Any):
        t0 = time.perf_counter()
        token = get_access_token()
        if token is None:
            raise ToolError("Sin cuenta de servicio autenticada")
        if d.alcance.value not in token.scopes:
            raise ToolError(f"La cuenta de servicio no tiene el alcance '{d.alcance.value}'")
        org = int((token.claims or {})["organizacion_id"])
        try:
            entrada = d.entrada.model_validate(kwargs)  # re-valida validadores de modelo
        except ValidationError as exc:
            raise ToolError(f"Entrada inválida: {exc.error_count()} error(es): "
                            + "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())) from exc
        clave = d.clave_idempotencia(org, entrada)
        evento = {
            "organizacion_id": org,
            "cuenta": token.client_id,
            "herramienta": d.nombre,
            "version_herramienta": d.version,
            "clave_idempotencia": clave,
            "hash_entrada": sha256_canon(entrada.model_dump(mode="json")),
            "hash_salida": None,
            "es_error": False,
        }

        def _correr():
            # El contexto de organización se fija DENTRO de la llamada (no depende de la petición HTTP)
            tok = ORG_ACTUAL.set(org)
            try:
                return d.ejecutar(entrada, org)
            finally:
                ORG_ACTUAL.reset(tok)

        try:
            try:
                with anyio.fail_after(TIEMPO_MAX_SINCRONA_S):
                    salida = await anyio.to_thread.run_sync(_correr, abandon_on_cancel=True)
            except TimeoutError as exc:
                raise ToolError(f"La herramienta superó {TIEMPO_MAX_SINCRONA_S:.0f} s; use su modo tarea") from exc
            datos = salida.model_dump(mode="json")
            cuerpo = json.dumps(datos, ensure_ascii=False)
            if len(cuerpo.encode()) > d.max_bytes_salida:
                raise ToolError(f"Salida de {len(cuerpo.encode())} bytes supera el máximo de {d.max_bytes_salida}")
            sospechas = valores_sospechosos(datos)
            if sospechas:
                raise ToolError("Salida bloqueada: posibles datos personales en " + ", ".join(sospechas[:5]))
            evento["hash_salida"] = sha256_canon(datos)
        except ToolError:
            evento["es_error"] = True
            raise
        finally:
            evento["duracion_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            if al_registrar is not None:
                await anyio.to_thread.run_sync(al_registrar, evento)
        return salida

    herramienta.__name__ = d.nombre
    herramienta.__doc__ = d.descripcion
    herramienta.__signature__ = inspect.Signature(_parametros(d), return_annotation=d.salida)  # type: ignore[attr-defined]
    return herramienta


def middleware_argumentos_desconocidos(registro: RegistroHerramientas):
    """Middleware del SDK (provisional en 2.x): rechaza argumentos que no están en el esquema.

    El modelo de argumentos que arma MCPServer ignora en silencio los campos extra; con esto un
    'cedula' o un campo mal escrito vuelve como isError en vez de perderse.
    """

    async def mw(ctx, call_next):
        if ctx.method == "tools/call" and isinstance(ctx.params, dict):
            nombre = ctx.params.get("name")
            args = ctx.params.get("arguments") or {}
            try:
                d = registro.obtener(nombre)
            except KeyError:
                return await call_next(ctx)
            extra = sorted(set(args) - set(d.entrada.model_fields))
            if extra:
                return CallToolResult(
                    content=[TextContent(type="text", text=f"Argumentos no permitidos: {', '.join(extra)}")],
                    is_error=True,
                )
        return await call_next(ctx)

    return mw


def construir_servidor(
    registro: RegistroHerramientas,
    *,
    token_verifier=None,
    auth=None,
    al_registrar: Callable[[dict[str, Any]], None] | None = None,
    middleware: list | None = None,
) -> MCPServer:
    mcp = MCPServer(
        "aquality-herramientas",
        version="0.1.0-spike",
        instructions="Herramientas deterministas de Aquality (solo lectura y cálculo).",
        token_verifier=token_verifier,
        auth=auth,
        middleware=[middleware_argumentos_desconocidos(registro), *(middleware or [])],
    )
    for d in registro.todas():
        mcp.add_tool(
            _envolver(d, al_registrar),
            name=d.nombre,
            title=d.titulo,
            description=d.descripcion,
            annotations=ToolAnnotations(
                read_only_hint=d.solo_lectura, idempotent_hint=True, destructive_hint=False, open_world_hint=False
            ),
            meta={
                "aquality/version": d.version,
                "aquality/nivel": d.nivel.value,
                "aquality/alcance": d.alcance.value,
                "aquality/modo": d.modo,
                "aquality/requiere_aprobacion": d.requiere_aprobacion,
            },
            structured_output=True,
        )
    return mcp
