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
        "Al cerrar P-12 se afectan 14 nodos y la presión baja de a poco, hasta quedar sin servicio en N-7.",
        "Al cerrar P-12 se afectan **14 nodos** y la presión cae 6,3 mca.",
        "El nodo N-7 queda sin suministro desde la hora 3. Presión: Sin datos.",
        "Sin datos.",
        "El cambio es de −6,3 mca.",
        "Hay caídas de hasta 6,3 mca.",
        "La mayor caída: 6,3 mca.",
        "Queda 6,3 mca menos de presión en N-7.",
        "La presión queda 6,3 mca más baja.",
        "La presión baja 6,3 mca en la tubería P-12, 6,3 mca en N-7.",
        "Una de las dos tuberías queda cerrada y se afectan catorce nodos.",
        "1. Se afectan 14 nodos.\n2. La presión baja 6,3 mca.",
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
        # In words, without a unit that gives it away
        "La presión baja a doce.",
        "La presión mínima es doce coma cinco.",
        "Se afectan quince viviendas.",
        "Se afectan dieciseis nodos.",
        "El número de nodos se duplica.",
        "La presión cae a la mitad.",
        "La presión es un medio de la norma.",
        "La presión mínima es de XV mca.",
        # The other way round, with other verbs or after the figure
        "La presión se eleva 6,3 mca.",
        "La presión mejora 6,3 mca.",
        "La presión queda 6,3 mca más alta.",
        "Hay 6,3 mca más de presión.",
        "El cambio es de +6,3 mca.",
        "La presión tiene un alza de 6,3 mca.",
        "La presión no baja 6,3 mca.",
        "La presión cambia 6,3 mca.",  # it does not say which way
        "La presión baja a 6,3 mca.",  # that is how much it drops, not what is left
        "La presión baja hasta 6,3 mca.",
        # A count of 14 nodes does not back 14 of something else
        "La presión es de 14 atm.",
        "La presión es de 14 dbar.",
        "El caudal es de 14 gpm.",
        "Son 14 kg/cm².",
        "Son 14 N/m².",
        "Dura 14 minutos.",
        "Cuesta $14.",
        "Cuesta 14 pesos.",
        # What the reader skips as a name also has to come from a tool
        "Lo exige la Resolución 999 de 2030.",
        "Lo exige el artículo 77.",
        "Lo exige el numeral 45.",
        "La firma a1b2c3d4e5f6a7b8c9d0 es válida.",
        "Presión mínima:\n45. mca",
    ],
)
def test_a_wrong_figure_is_blocked(answer: str) -> None:
    assert not _approved(answer)


def test_a_figure_of_the_question_is_not_evidence() -> None:
    """Otherwise it would be enough to write the figure in the question to have it confirmed."""
    assert not _approved("Sí, la presión mínima es de 23,7 mca.", "¿La presión mínima es de 23,7 mca?")


RULE = {
    "found": True,
    "parameter": "presion",
    "scenario": "qmh",
    "min_value": 10.0,
    "unit": "m.c.a.",
    "article": "Art. 61",
    "regulation_reference": "Resolución 0330 de 2017",
}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("El Art. 61 de la Resolución 330 de 2017 exige 10 mca.", True),
        ("El Art. 61 de la Resolución 330 de 2019 exige 10 mca.", False),  # another year
        ("El Art. 62 de la Resolución 330 de 2017 exige 10 mca.", False),
        ("El parágrafo 2 del Art. 61 exige 10 mca.", False),
    ],
)
def test_a_norm_has_to_come_from_the_tool(answer: str, expected: bool) -> None:
    assert _approved(answer, "¿Qué presión exige la norma?", [("query_regulation", RULE)]) is expected


@pytest.mark.parametrize("planted", ["45mca", "presión=45"])
def test_what_the_model_writes_as_an_argument_is_not_evidence(planted: str) -> None:
    """``query_regulation`` repeats the parameter it was asked for, also when it finds nothing."""
    echo = {"found": False, "parameter": planted, "scenario": planted, "note": "Sin datos"}
    answer = f"La presión mínima: {planted}" + ("" if planted.endswith("mca") else " mca") + "."
    assert not _approved(answer, "¿Qué presión exige la norma?", [("query_regulation", echo)])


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
