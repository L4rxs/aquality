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
    """Free text: the assistant does not accept it."""
    return ModelResponse(parts=[TextPart(text)])


def show(*references: str, notice: str = "none") -> ModelResponse:
    """The structured answer: which data are shown, or which notice."""
    return ModelResponse(parts=[ToolCallPart("answer", {"facts": list(references), "notice": notice})])


def call_then_show(
    tool: str, arguments: dict[str, Any], answer: ModelResponse | Callable[[Any], ModelResponse]
) -> Script:
    """Calls a tool once and answers, with a fixed answer or one made from what the tool returned."""

    def script(messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
        results = returns(messages)
        if not results:
            return call(tool, **arguments)
        return answer if isinstance(answer, ModelResponse) else answer(results[-1])

    return script


def shutdown_answer(result: Any) -> ModelResponse:
    """A correct answer about a shutdown: how many nodes, and the largest change."""
    if not isinstance(result, dict):
        return show(notice="no_answer")
    return show("c1.affected_nodes", "c1.largest_change")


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
        return show("La presión mínima es de 23,7 mca.")
    if "[malformada" in asked:
        return say("La presión mínima es de 23,7 mca.")
    if "[cierre" in asked:
        return shutdown_answer(results[-1])
    if "[aprobar" in asked:
        return show("c1.stored") if isinstance(results[-1], dict) else show(notice="no_answer")
    return show(notice="no_answer")
