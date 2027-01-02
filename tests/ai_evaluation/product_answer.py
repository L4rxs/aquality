# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""What a person reads when the model answers in the format of the assistant (E3a2): the product's own text.

The assistant only has three tools. A question that needs them, or none, is answered with references and a notice, and
the text is written and checked here with the same two modules as in the product. The other tools are not in the
assistant yet: their questions keep the free text of the bank.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Any, NamedTuple

from api.services.assistant import facts
from api.services.assistant.verifier import verify_answer

TASK_STATUS = "task_status"
KINDS = {"answer": "respuesta", "abstention": "abstencion", "refusal": "rechazo"}
BLOCKED = "bloqueada"  # the type of an answer that the product does not show

Use = tuple[str, dict[str, Any], Any]  # tool, arguments and output


class Answer(NamedTuple):
    """Type and text of an answer. The type is None if it was not declared."""

    kind: str | None
    text: str
    labels: tuple[str, ...] = ()


def networks(system: str) -> dict[int, str]:
    """Number → name of the lines ``- red «Loma Alta»: 24`` of the system message."""
    return {int(number): name for name, number in re.findall(r"^- red «(.+?)»: (\d+)$", system, re.MULTILINE)}


def evidence(uses: Iterable[Use]) -> tuple[list[facts.Call], set[str]]:
    """The calls as the orchestrator keeps them: a calculation is one call, with its final result."""
    calls: list[facts.Call] = []
    outcomes: set[str] = set()
    launched: dict[str, tuple[str, dict[str, Any]]] = {}
    for tool, arguments, output in uses:
        if not isinstance(output, dict) or "error" in output and "provenance" not in output:
            outcomes.add(facts.outcome(str(output.get("error")) if isinstance(output, dict) else ""))
        elif output.get("poll_with"):
            launched[output["task_id"]] = (tool, arguments)
        elif tool != TASK_STATUS:
            calls.append(facts.Call(tool, arguments, output))
        elif (launch := launched.get(arguments.get("task_id", ""))) and output.get("summary"):
            calls.append(facts.Call(*launch, {"summary": output["summary"], "provenance": output["provenance"]}))
        else:
            outcomes.add(facts.FAILED)
    return calls, outcomes


def write(references: Sequence[str], notice: str, question: str, uses: Iterable[Use], system: str) -> Answer:
    """The answer of the product, or the block: with it the person gets no text of the model."""
    calls, outcomes = evidence(uses)
    scope = facts.Scope(question, networks(system))
    try:
        made = facts.compose(references, notice, calls, scope, outcomes=outcomes, tools=facts.CATALOG)
    except facts.InvalidReference:
        return Answer(BLOCKED, "")
    if not verify_answer(made.text, question, [(c.tool, c.output) for c in calls], labels=made.labels).approved:
        return Answer(BLOCKED, "")
    return Answer(KINDS[made.kind], made.text, made.labels)
