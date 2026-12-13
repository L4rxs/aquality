"""Spike Celery: cola `agentes`, tarea que corre el agente hasta pedir aprobación y tarea que reanuda.

El estado diferido vive en PostgreSQL (asistente_ejecuciones.historial + asistente_aprobaciones), NO en
memoria del worker: la reanudación puede correr en otro proceso u otro worker. Contexto RLS por transacción
con set_config('role'|'app.organizacion_id'|'app.usuario_id', ..., true), como src/api/core/rls.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import psycopg
from celery import Celery
from psycopg.types.json import Jsonb

from agente_spike import LIMITES, construir_agente, modelo_prueba, verificar_fidelidad, volcar_estado
from pydantic_ai import DeferredToolRequests, DeferredToolResults, ModelMessagesTypeAdapter, ToolApproved, ToolDenied
from pydantic_ai.exceptions import UsageLimitExceeded

DSN = os.environ["SPK_DSN"]
URL_MCP = os.environ["SPK_URL_MCP"]
app = Celery("spk", broker=os.environ["SPK_BROKER"], backend=os.environ["SPK_BROKER"])
app.conf.update(task_serializer="json", accept_content=["json"], result_serializer="json",
                task_acks_late=True, task_reject_on_worker_lost=True, worker_prefetch_multiplier=1,
                task_routes={"tareas_spike.*": {"queue": "agentes"}},
                task_annotations={"tareas_spike.ejecutar_asistente": {"soft_time_limit": 270, "time_limit": 300},
                                  "tareas_spike.reanudar_asistente": {"soft_time_limit": 270, "time_limit": 300}})


def conectar(org: int, usuario: int):
    c = psycopg.connect(DSN)
    c.execute("SELECT set_config('role', 'aquality_rls', false), set_config('app.organizacion_id', %s, false), "
              "set_config('app.usuario_id', %s, false)", (str(org), str(usuario)))
    return c


def _cerrar_ejecucion(c, ejecucion_id: int, res) -> str:
    msgs = res.all_messages()
    historial = Jsonb(json.loads(ModelMessagesTypeAdapter.dump_json(msgs)))
    if isinstance(res.output, DeferredToolRequests):
        for call in res.output.approvals:
            c.execute("INSERT INTO asistente_aprobaciones (ejecucion_id, organizacion_id, tool_call_id, herramienta, argumentos) "
                      "VALUES (%s, aq_org_actual(), %s, %s, %s)",
                      (ejecucion_id, call.tool_call_id, call.tool_name, Jsonb(res.output.validated_args.get(call.tool_call_id, call.args_as_dict()))))
        estado = "esperando_aprobacion"
        c.execute("UPDATE asistente_ejecuciones SET estado=%s, historial=%s, uso=%s, actualizada_en=now() WHERE id=%s",
                  (estado, historial, Jsonb({"requests": res.usage.requests, "tool_calls": res.usage.tool_calls}), ejecucion_id))
        return estado
    fidelidad = verificar_fidelidad(msgs, res.output)
    estado = "completada" if fidelidad["ok"] else "bloqueada_fidelidad"
    c.execute("UPDATE asistente_ejecuciones SET estado=%s, historial=%s, respuesta=%s, fidelidad=%s, uso=%s, actualizada_en=now() WHERE id=%s",
              (estado, historial, res.output if fidelidad["ok"] else None, Jsonb(fidelidad),
               Jsonb({"requests": res.usage.requests, "tool_calls": res.usage.tool_calls}), ejecucion_id))
    return estado


@app.task(name="tareas_spike.ejecutar_asistente", bind=True)
def ejecutar_asistente(self, ejecucion_id: int, org: int, usuario: int) -> dict:
    with conectar(org, usuario) as c:
        fila = c.execute("SELECT pregunta FROM asistente_ejecuciones WHERE id=%s", (ejecucion_id,)).fetchone()
        c.execute("UPDATE asistente_ejecuciones SET estado='ejecutando', task_id=%s WHERE id=%s", (self.request.id, ejecucion_id))
        c.commit()
        try:
            res = construir_agente(modelo_prueba(), URL_MCP).run_sync(fila[0], usage_limits=LIMITES)
        except UsageLimitExceeded as e:
            c.execute("UPDATE asistente_ejecuciones SET estado='rechazada_limite', error=%s WHERE id=%s", (str(e)[:500], ejecucion_id))
            return {"estado": "rechazada_limite"}
        estado = _cerrar_ejecucion(c, ejecucion_id, res)
        return {"estado": estado, "pid_worker": os.getpid()}


@app.task(name="tareas_spike.reanudar_asistente", bind=True)
def reanudar_asistente(self, ejecucion_id: int, org: int, usuario: int) -> dict:
    with conectar(org, usuario) as c:
        historial = c.execute("SELECT historial FROM asistente_ejecuciones WHERE id=%s AND estado='esperando_aprobacion' FOR UPDATE",
                              (ejecucion_id,)).fetchone()
        if historial is None:
            return {"estado": "error", "mensaje": "la ejecución no espera aprobación"}
        decisiones = c.execute("SELECT tool_call_id, estado, motivo, decidido_por FROM asistente_aprobaciones "
                               "WHERE ejecucion_id=%s", (ejecucion_id,)).fetchall()
        if any(d[1] == "pendiente" for d in decisiones):
            return {"estado": "error", "mensaje": "hay aprobaciones sin decidir"}
        resultados = DeferredToolResults()
        for tool_call_id, estado, motivo, decidido_por in decisiones:
            resultados.approvals[tool_call_id] = ToolApproved() if estado == "aprobada" else ToolDenied(
                f"Rechazado por una persona: {motivo or 'sin motivo'}")
            resultados.answered_by[tool_call_id] = f"usuario:{decidido_por}"
        c.execute("UPDATE asistente_ejecuciones SET estado='ejecutando', task_id=%s WHERE id=%s", (self.request.id, ejecucion_id))
        msgs = ModelMessagesTypeAdapter.validate_python(historial[0])
        res = construir_agente(modelo_prueba(), URL_MCP).run_sync(
            message_history=msgs, deferred_tool_results=resultados, usage_limits=LIMITES)
        estado = _cerrar_ejecucion(c, ejecucion_id, res)
        return {"estado": estado, "pid_worker": os.getpid()}
