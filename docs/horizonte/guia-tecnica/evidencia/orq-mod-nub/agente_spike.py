"""Módulo compartido del spike ORQ-MOD-NUB: agente PydanticAI 2.81.0 + MCPToolset + aprobación.

Lo importan los procesos A (pide aprobación) y B/C (reanudan) para demostrar que el estado diferido
se serializa a JSON y se reanuda en OTRO proceso (como dos tareas Celery distintas).
"""

from __future__ import annotations

import json
import os
import re
from decimal import Decimal, InvalidOperation
from typing import Any

# Modo sin Internet (R-PRI-04): verificado en pydantic_ai/_version_check.py y _display.py de 2.81.0.
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from pydantic_ai import Agent, DeferredToolRequests, ModelMessagesTypeAdapter  # noqa: E402
from pydantic_ai.mcp import MCPToolset  # noqa: E402
from pydantic_ai.messages import (  # noqa: E402
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel  # noqa: E402
from pydantic_ai.tools import RunContext, ToolDefinition  # noqa: E402
from pydantic_ai.usage import UsageLimits  # noqa: E402

TOKEN = "cambiar-en-instalacion"

# Lista blanca del ORQUESTADOR (no se confía solo en lo que diga el servidor): toda herramienta que
# no esté aquí como de solo lectura requiere aprobación (denegar por defecto, R-AUT-02).
HERRAMIENTAS_SOLO_LECTURA = frozenset({"analizar_cierre"})

LIMITES = UsageLimits(request_limit=8, tool_calls_limit=6)


def requiere_aprobacion(ctx: RunContext[Any], tool_def: ToolDefinition, args: dict[str, Any]) -> bool:
    """Política: aprobación si no está en la lista blanca o si el servidor la marca en `meta`."""
    meta = (tool_def.metadata or {}).get("meta") or {}
    return tool_def.name not in HERRAMIENTAS_SOLO_LECTURA or bool(meta.get("aquality/requiere_aprobacion"))


def toolset_mcp(url: str) -> Any:
    return MCPToolset(url, id="aquality", auth=TOKEN, init_timeout=5, read_timeout=60).approval_required(
        requiere_aprobacion
    )


def _partes(messages: list[ModelMessage]):
    for m in messages:
        for p in m.parts:
            yield m, p


def modelo_guionizado(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    """Modelo de prueba determinista (FunctionModel): 1) cierre, 2) borrador, 3) redacta con cifras."""
    retornos = {p.tool_name: p for _, p in _partes(messages) if isinstance(p, ToolReturnPart)}
    if "analizar_cierre" not in retornos:
        return ModelResponse(parts=[ToolCallPart("analizar_cierre", {"red_id": 9, "tuberia_id": "P-118"})])
    if "preparar_orden_trabajo" not in retornos:
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "preparar_orden_trabajo", {"red_id": 9, "tuberia_id": "P-118", "motivo": "cierre programado"}
                )
            ]
        )
    cierre = retornos["analizar_cierre"].content
    if isinstance(cierre, str):
        cierre = json.loads(cierre)
    orden = retornos["preparar_orden_trabajo"].content
    texto = (
        f"Al cerrar P-118 quedan {cierre['afectados']} nudos afectados, {cierre['sin_servicio']} sin servicio; "
        f"caída máxima {str(cierre['caida_maxima_mca']).replace('.', ',')} mca "
        f"(mínima normativa {cierre['presion_minima_mca']} mca). Orden: {orden}"
    )
    return ModelResponse(parts=[TextPart(texto)])


def construir_agente(model: Any, url_mcp: str) -> Agent:
    return Agent(
        model,
        toolsets=[toolset_mcp(url_mcp)],
        output_type=[str, DeferredToolRequests],
        instructions="Asistente de Aquality. Toda cifra sale de una herramienta.",
        retries=1,
    )


def modelo_prueba() -> FunctionModel:
    return FunctionModel(modelo_guionizado, model_name="funcion-de-prueba")


# ───────────── Verificador determinista de fidelidad numérica (R-AUT-03) ─────────────

_NUM = re.compile(r"(?<![\w-])[-−]?\d{1,3}(?:\.\d{3})+(?:,\d+)?|(?<![\w-])[-−]?\d+(?:[.,]\d+)?")


def _normalizar(token: str) -> Decimal | None:
    t = token.replace("−", "-")
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+(?:,\d+)?", t):  # 1.592 o 1.592,5 (es-CO)
        t = t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", ".")
    try:
        return Decimal(t).normalize()
    except InvalidOperation:
        return None


def numeros_de_texto(texto: str) -> list[tuple[str, Decimal]]:
    return [(m.group(0), d) for m in _NUM.finditer(texto) if (d := _normalizar(m.group(0))) is not None]


def _numeros_json(valor: Any, salida: set[Decimal]) -> None:
    if isinstance(valor, bool):
        return
    if isinstance(valor, (int, float)):
        salida.add(Decimal(str(valor)).normalize())
    elif isinstance(valor, str):
        salida.update(d for _, d in numeros_de_texto(valor))
    elif isinstance(valor, dict):
        for v in valor.values():
            _numeros_json(v, salida)
    elif isinstance(valor, (list, tuple)):
        for v in valor:
            _numeros_json(v, salida)


def verificar_fidelidad(messages: list[ModelMessage], respuesta: str) -> dict[str, Any]:
    """Cada número de `respuesta` debe estar en una salida de herramienta de ESTA ejecución.

    Los números que aparecen en la pregunta del usuario (identificadores como P-118) se aceptan como
    "eco de la pregunta" y se reportan aparte. Todo lo demás es una violación.
    """
    de_herramientas: set[Decimal] = set()
    de_pregunta: set[Decimal] = set()
    for _, p in _partes(messages):
        if isinstance(p, ToolReturnPart):
            contenido = p.content
            if isinstance(contenido, str):
                try:
                    contenido = json.loads(contenido)
                except ValueError:
                    pass
            _numeros_json(contenido, de_herramientas)
        elif isinstance(p, UserPromptPart) and isinstance(p.content, str):
            de_pregunta.update(d for _, d in numeros_de_texto(p.content))
    respaldados, eco, violaciones = [], [], []
    for token, d in numeros_de_texto(respuesta):
        if d in de_herramientas:
            respaldados.append(token)
        elif d in de_pregunta:
            eco.append(token)
        else:
            violaciones.append(token)
    return {"ok": not violaciones, "respaldados": respaldados, "eco_pregunta": eco, "violaciones": violaciones}


def volcar_estado(messages: list[ModelMessage], diferidas: DeferredToolRequests) -> str:
    """Estado diferido serializable (lo que se guardaría en BD entre dos tareas Celery)."""
    return json.dumps(
        {
            "historial": json.loads(ModelMessagesTypeAdapter.dump_json(messages)),
            "aprobaciones_pendientes": [
                {"tool_call_id": c.tool_call_id, "herramienta": c.tool_name, "args": c.args_as_dict()}
                for c in diferidas.approvals
            ],
        },
        ensure_ascii=False,
    )


def cargar_historial(estado_json: str) -> list[ModelMessage]:
    return ModelMessagesTypeAdapter.validate_python(json.loads(estado_json)["historial"])


__all__ = [
    "LIMITES",
    "ModelRequest",
    "cargar_historial",
    "construir_agente",
    "modelo_prueba",
    "verificar_fidelidad",
    "volcar_estado",
]
