"""Proceso A (equivale a la tarea Celery que corre el agente hasta pedir aprobación)."""
import json
import sys

from agente_spike import LIMITES, construir_agente, modelo_prueba, volcar_estado
from pydantic_ai import DeferredToolRequests

url, salida, registro = sys.argv[1], sys.argv[2], sys.argv[3]
agente = construir_agente(modelo_prueba(), url)
res = agente.run_sync("¿Qué pasa si cierro la tubería P-118 de la red 9? Prepara la orden.", usage_limits=LIMITES)
print("tipo de salida:", type(res.output).__name__)
assert isinstance(res.output, DeferredToolRequests)
print("aprobaciones pendientes:", [(c.tool_name, c.tool_call_id, c.args_as_dict()) for c in res.output.approvals])
print("validated_args:", res.output.validated_args)
estado = volcar_estado(res.all_messages(), res.output)
open(salida, "w", encoding="utf-8").write(estado)
print("estado serializado (bytes):", len(estado.encode()))
print("ejecuciones en el servidor MCP tras A:", [json.loads(l)["herramienta"] for l in open(registro)])
print("uso:", res.usage)
