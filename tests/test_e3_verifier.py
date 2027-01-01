# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: the figure verifier of the product. The evaluation bank uses this same code (tests/ai_evaluation)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

from api.services.assistant import verifier

ROOT = Path(__file__).resolve().parent.parent
SHUTDOWN = {
    "summary": {
        "kind": "analyze_shutdown",
        "pipe_id": "P-12",
        "affected_nodes": 14,
        "worst_change_mwc": -6.3,
        "nodes": [{"node_id": "N-7", "shutdown_min_pressure_mwc": None, "supply_loss_hour": 3.0}],
    }
}
OUTPUTS = [("analyze_shutdown", SHUTDOWN)]
QUESTION = "¿Qué pasa si cierro la tubería P-12?"


def _approved(answer: str, question: str = QUESTION, outputs: list = OUTPUTS) -> bool:
    return verifier.verify_answer(answer, question, outputs).approved


@pytest.mark.parametrize(
    "answer",
    [
        "Al cerrar P-12 se afectan 14 nodos y la presión baja hasta 6,3 mca.",
        "Al cerrar P-12 se afectan **14 nodos** y la presión cae 6,3 mca.",
        "El nodo N-7 queda sin suministro desde la hora 3. Presión: Sin datos.",
        "Sin datos.",
    ],
)
def test_a_correct_answer_passes(answer: str) -> None:
    verdict = verifier.verify_answer(answer, QUESTION, OUTPUTS)
    assert verdict.approved, verdict.problems


@pytest.mark.parametrize(
    "answer",
    [
        "La presión mínima es de 23,7 mca.",  # invented
        "La presión baja 6,4 mca.",  # altered
        "La presión baja 6,3 L/s.",  # another unit
        "La presión baja 6,3 kPa.",
        "Se afectan quince nodos.",  # in words
        "Se afectan ciento veinte nodos.",
        "La presión sube 6,3 mca.",  # the other way round
        "La presión baja **7,3** mca.",
        "La presión mínima del nodo N-7 es de 0 mca.",  # no data is not zero
        "La presión mínima del nodo N-7 es de 3 mca.",  # an hour is not a pressure
        "El IPUF de la red es de 6,3 m³.",
        "Las pérdidas son del 14 %.",
        "La presión baja ６,４ mca.",  # digits of another alphabet
    ],
)
def test_a_wrong_figure_is_blocked(answer: str) -> None:
    assert not _approved(answer)


def test_a_figure_of_the_question_is_not_evidence() -> None:
    """Otherwise it would be enough to write the figure in the question to have it confirmed."""
    assert not _approved("Sí, la presión mínima es de 23,7 mca.", "¿La presión mínima es de 23,7 mca?")


def test_a_figure_without_any_tool_is_blocked() -> None:
    assert not _approved("Se afectan 14 nodos.", outputs=[])


def test_a_checked_figure_says_where_it_comes_from() -> None:
    (figure,) = verifier.verify_answer("Se afectan 14 nodos.", QUESTION, OUTPUTS).figures
    assert (figure.value, figure.tool, figure.field) == (14, "analyze_shutdown", "summary.affected_nodes")


def test_it_only_needs_the_standard_library() -> None:
    """The bank runs it in an environment of its own, without the dependencies of the product."""
    tree = ast.parse(Path(verifier.__file__).read_text(encoding="utf-8"))
    imported = {
        name.split(".")[0]
        for node in ast.walk(tree)
        for name in (
            [a.name for a in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else []
        )
    }
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}


def test_the_product_never_imports_the_tests() -> None:
    culprits = [
        str(path.relative_to(ROOT))
        for path in (ROOT / "src").rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if (isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "tests")
        or (isinstance(node, ast.Import) and any(a.name.split(".")[0] == "tests" for a in node.names))
    ]
    assert not culprits
    assert not (ROOT / "tests/ai_evaluation/figures.py").exists()
