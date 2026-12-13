"""Spike 03: UsageLimits, tool_timeout y verificador de fidelidad numérica (sin red, sin modelo)."""
import os
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1"); os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
import asyncio, sys, time

from pydantic_ai import Agent
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import UsageLimits

from agente_spike import verificar_fidelidad

print("== 1. tool_calls_limit: un modelo que repite la herramienta se corta ==")
def bucle(messages, info):
    return ModelResponse(parts=[ToolCallPart("eco", {"x": 1})])
ag = Agent(FunctionModel(bucle))
@ag.tool_plain
def eco(x: int) -> int:
    return x
try:
    ag.run_sync("hola", usage_limits=UsageLimits(request_limit=10, tool_calls_limit=3))
except UsageLimitExceeded as e:
    print("UsageLimitExceeded:", e)

print("== 2. request_limit ==")
try:
    ag.run_sync("hola", usage_limits=UsageLimits(request_limit=2))
except UsageLimitExceeded as e:
    print("UsageLimitExceeded:", e)

print("== 3. tool_timeout del Agent: herramienta lenta ==")
ag2 = Agent(TestModel(call_tools=["lenta"]), tool_timeout=0.5, retries=0)
@ag2.tool_plain
async def lenta() -> str:
    await asyncio.sleep(3)
    return "tarde"
t = time.perf_counter()
try:
    r = ag2.run_sync("x")
    print("salida:", r.output)
except Exception as e:
    print(type(e).__name__, ":", str(e)[:200])
print("segundos:", round(time.perf_counter() - t, 2))

print("== 4. Verificador de fidelidad: respuesta con cifra inventada ==")
historial = [
    ModelRequest(parts=[UserPromptPart("¿Qué nudos quedan bajo 15 mca si cierro P-118?")]),
    ModelResponse(parts=[ToolCallPart("analizar_cierre", {"red_id": 9, "tuberia_id": "P-118"}, tool_call_id="c1")]),
    ModelRequest(parts=[ToolReturnPart("analizar_cierre", {"afectados": 17, "caida_maxima_mca": -18.42, "total_nodos": 1592}, tool_call_id="c1")]),
]
for texto in [
    "Quedan 17 nudos afectados de 1.592; la caída máxima es -18,42 mca.",
    "Quedan 17 nudos afectados bajo 15 mca.",
    "Quedan 17 nudos afectados y la caída es de 22,5 mca, unas 2 horas.",
]:
    print(repr(texto), "->", verificar_fidelidad(historial, texto))
