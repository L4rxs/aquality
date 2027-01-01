# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Scripted models for the assistant tests: they decide with fixed rules, without any language model."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from tests import assistant_tool

Script = Callable[[list[ModelMessage], AgentInfo], ModelResponse]


def returns(messages: list[ModelMessage]) -> list[Any]:
    """What the tools returned so far, in order."""
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def question(messages: list[ModelMessage]) -> str:
    return next(
        str(part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    )


def call(tool: str, **arguments: Any) -> ModelResponse:
    return ModelResponse(parts=[ToolCallPart(tool, arguments)])


def say(text: str) -> ModelResponse:
    return ModelResponse(parts=[TextPart(text)])


def call_then_say(tool: str, arguments: dict[str, Any], answer: str | Callable[[Any], str]) -> Script:
    """Calls a tool once and answers, with a fixed text or one made from what the tool returned."""

    def script(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        results = returns(messages)
        if not results:
            return call(tool, **arguments)
        return say(answer if isinstance(answer, str) else answer(results[-1]))

    return script


def shutdown_answer(result: Any) -> str:
    """A correct answer about a shutdown, with the figures of the simulation."""
    if not isinstance(result, dict):
        return "El cálculo no terminó. Sin datos."
    summary = result["summary"]
    change = summary["worst_change_mwc"]
    drop = "Sin datos de la caída de presión." if change is None else f"La mayor caída es de {_co(abs(change))} mca."
    return f"Si se cierra {summary['pipe_id']}, se afectan {summary['affected_nodes']} nodos. {drop}"


def _co(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def by_keyword(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    """Model of the worker: the question says what it has to do, as ``[cierre red=5 tubo=P-1]``."""
    asked = question(messages)
    results = returns(messages)
    numbers = dict(re.findall(r"(\w+)=([\w-]+)", asked))
    if "[lento" in asked and not results:
        time.sleep(float(numbers["segundos"]))
        return call("query_regulation", query={"query_type": "parameter", "parameter": "presion"})
    if "[cierre" in asked and not results:
        return call("analyze_shutdown", network_id=int(numbers["red"]), pipe_id=numbers["tubo"])
    if "[aprobar" in asked and not results:
        return call(assistant_tool.NAME, network_id=int(numbers["red"]), note="nota secreta de prueba")
    if "[inventa" in asked:
        return say("La presión mínima es de 23,7 mca.")
    if "[cierre" in asked:
        return say(shutdown_answer(results[-1]))
    if "[aprobar" in asked:
        return say("La nota quedó guardada." if isinstance(results[-1], dict) else "No se aprobó: no se hizo nada.")
    return say("Sin datos.")
