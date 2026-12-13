"""Proceso B/C (equivale a la tarea Celery que reanuda tras la decisión humana con reautenticación)."""
import json
import sys

from agente_spike import LIMITES, cargar_historial, construir_agente, modelo_prueba, verificar_fidelidad
from pydantic_ai import DeferredToolResults, ToolApproved, ToolDenied

url, estado_path, decision, registro = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
estado_json = open(estado_path, encoding="utf-8").read()
historial = cargar_historial(estado_json)
pendientes = json.loads(estado_json)["aprobaciones_pendientes"]
print("historial cargado: mensajes =", len(historial), "| pendientes =", [p["herramienta"] for p in pendientes])
resultados = DeferredToolResults()
for p in pendientes:
    resultados.approvals[p["tool_call_id"]] = (
        ToolApproved() if decision == "aprobar" else ToolDenied("Rechazado por el ingeniero: no corresponde")
    )
    resultados.answered_by[p["tool_call_id"]] = "usuario:7"
agente = construir_agente(modelo_prueba(), url)
res = agente.run_sync(message_history=historial, deferred_tool_results=resultados, usage_limits=LIMITES)
print("tipo de salida:", type(res.output).__name__)
print("respuesta:", res.output)
retorno = [p for m in res.all_messages() for p in m.parts if getattr(p, "tool_name", None) == "preparar_orden_trabajo" and p.part_kind == "tool-return"]
print("retorno de la herramienta diferida visto por el modelo:", [(r.content, getattr(r, "answered_by", None)) for r in retorno])
print("ejecuciones en el servidor MCP tras", decision, ":", [json.loads(l)["herramienta"] for l in open(registro)])
print("fidelidad numérica:", verificar_fidelidad(res.all_messages(), res.output))
