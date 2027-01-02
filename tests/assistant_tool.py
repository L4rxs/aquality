# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""A tool that asks for approval, only for the tests of the assistant (E3a). No tool of the product uses approvals yet."""

from __future__ import annotations

from api.core.sessions import redis_client
from api.services.assistant import facts
from api.services.tools import registry
from api.services.tools.access import EVERYONE, TOOL_ACCESS, ToolAccess
from api.services.tools.base import ToolDefinition, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance

NAME = "write_test_note"
COUNTER = "prueba:asistente:ejecuciones"


class NoteInput(ToolInput):
    network_id: int
    note: str
    urgent: bool = False  # the script leaves it out: the server fills it in


class NoteOutput(ToolOutput):
    stored: bool


def _execute(inp: NoteInput, organization_id: int) -> NoteOutput:
    redis_client().incr(f"{COUNTER}:{organization_id}")
    provenance = build_provenance(
        tool_name=NAME, tool_version="1.0.0", classification="importado", engine_version=SQL_ENGINE_VERSION
    )
    return NoteOutput(stored=True, provenance=provenance)


def _describe(call: str, item: facts.Call, _scope: facts.Scope) -> facts.Sheet:
    said = "La nota quedó guardada"
    fact = facts.Fact(
        f"{call}.stored", said, None, "nota", "guardada", None, "guardada", NAME, "stored", "Nota de prueba"
    )
    return facts.Sheet("Nota de prueba", [fact] if item.output["stored"] else [])


def install() -> None:
    """Registers it in this process: the API, the worker or the tests."""
    if NAME in TOOL_ACCESS:
        return
    registry.register(
        ToolDefinition(
            name=NAME,
            title="Nota de prueba",
            description="Guarda una nota de prueba.",
            version="1.0.0",
            input_model=NoteInput,
            output_model=NoteOutput,
            scope="herramientas:calcular",
            level="A2",
            mode="sincrona",
            read_only=False,
            requires_approval=True,
            execute=_execute,
        )
    )
    facts.CATALOG[NAME] = _describe
    TOOL_ACCESS[NAME] = ToolAccess("POST", "/prueba", EVERYONE)
