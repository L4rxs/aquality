"""Spike 12: el modelo solo VE las herramientas de la lista blanca de E3 (FilteredToolset) y la
política de aprobación sigue aplicándose encima. Servidor MCP del spike 02 (servidor_mcp_spike.py).
Uso: python 12_filtro_herramientas.py <url_mcp>"""
import os, sys
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1"); os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
from pydantic_ai import Agent, DeferredToolRequests
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

URL = sys.argv[1]
VISTAS = []
E3_PERMITIDAS = frozenset({"analizar_cierre"})


def guion(messages, info):
    VISTAS.append(sorted(t.name for t in info.function_tools))
    if not any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
        return ModelResponse(parts=[ToolCallPart("analizar_cierre", {"red_id": 9, "tuberia_id": "P-118"})])
    return ModelResponse(parts=[TextPart("ok")])


def construir(filtrar: bool):
    ts = MCPToolset(URL, id="aquality", auth="cambiar-en-instalacion")
    if filtrar:
        ts = ts.filtered(lambda ctx, td: td.name in E3_PERMITIDAS)
    ts = ts.approval_required(lambda ctx, td, args: td.name not in E3_PERMITIDAS)
    return Agent(FunctionModel(guion), toolsets=[ts], output_type=[str, DeferredToolRequests])


for filtrar in (False, True):
    VISTAS.clear()
    r = construir(filtrar).run_sync("¿Qué pasa si cierro P-118?")
    print(f"filtrado={filtrar}: herramientas que ve el modelo={VISTAS[0]} | salida={type(r.output).__name__}:{r.output!r}")
