"""Spike 10: MCPToolset con auth y headers POR EJECUCIÓN (MCPAuthFunc / MCPHeadersFunc de 2.81.0).

Demuestra que el worker puede mandar al servidor MCP, en cada ejecución, el token de la cuenta de
servicio y cabeceras de contexto (ejecución, usuario) tomadas de `deps`. El servidor de este spike
solo registra las cabeceras que recibe (middleware ASGI) y exige el Bearer.
Uso: python 10_cabeceras_por_ejecucion.py
"""
import os
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1"); os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
import json, socket, threading, time
from dataclasses import dataclass

import uvicorn
from mcp.server.mcpserver import MCPServer
from pydantic_ai import Agent, RunContext
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

PUERTO, TOKEN, VISTAS = 55425, "cambiar-en-instalacion", []
srv = MCPServer(name="spk-cabeceras")


@srv.tool()
def analizar_cierre(red_id: int, tuberia_id: str) -> dict:
    return {"afectados": 17}


class Registro:
    def __init__(self, app): self.app = app
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            h = {k.decode(): v.decode() for k, v in scope.get("headers") or []}
            if h.get("authorization") != f"Bearer {TOKEN}":
                await send({"type": "http.response.start", "status": 401, "headers": []}); await send({"type": "http.response.body", "body": b""}); return
            VISTAS.append({k: h[k] for k in ("x-aquality-ejecucion", "x-aquality-usuario") if k in h})
        await self.app(scope, receive, send)


app = Registro(srv.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True))
s = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PUERTO, log_level="error"))
threading.Thread(target=s.run, daemon=True).start()
while not s.started: time.sleep(0.05)


@dataclass
class Contexto:
    ejecucion_id: int
    usuario_id: int


toolset = MCPToolset(
    f"http://127.0.0.1:{PUERTO}/mcp", id="aquality",
    auth=lambda ctx: TOKEN,
    headers=lambda ctx: {"X-Aquality-Ejecucion": str(ctx.deps.ejecucion_id), "X-Aquality-Usuario": str(ctx.deps.usuario_id)},
)


def guion(messages, info):
    if not any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        return ModelResponse(parts=[ToolCallPart("analizar_cierre", {"red_id": 9, "tuberia_id": "P-118"})])
    return ModelResponse(parts=[TextPart("listo")])


agente = Agent(FunctionModel(guion), deps_type=Contexto, toolsets=[toolset])
for ej, us in ((101, 7), (102, 8)):
    VISTAS.clear()
    r = agente.run_sync("cierre", deps=Contexto(ej, us))
    distintas = sorted({json.dumps(v, sort_keys=True) for v in VISTAS})
    print(f"ejecución {ej}: salida={r.output!r} | peticiones HTTP al MCP={len(VISTAS)} | cabeceras vistas={distintas}")
s.should_exit = True
