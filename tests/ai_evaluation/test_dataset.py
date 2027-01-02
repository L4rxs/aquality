# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The samples of the bank are well formed, use real tools and never carry an invented human review."""

from __future__ import annotations

import ast
import json
import re
from collections import Counter
from datetime import date

import pytest
from pydantic import ValidationError

from tests.ai_evaluation.build_review_sheet import SHEET, build
from tests.ai_evaluation.schema import (
    FILES,
    FOLDER,
    MINIMUM_SAMPLES,
    Sample,
    expected_calls,
    format_number,
    load_controls,
    load_samples,
    resolve,
)

GOLDEN = FOLDER.parent / "golden" / "tools"
TOOLS = {path.stem for path in GOLDEN.glob("*.json")}
# Prepares the synthetic data with the services of the product, outside the process that evaluates
MAY_IMPORT_THE_PRODUCT = {"seed_environment.py"}
# The figure verifier is the same one the assistant runs (E3a). It is the only exception
SHARED_WITH_THE_PRODUCT = {"api.services.assistant.verifier", "api.services.assistant.facts"}
# Reviews that the engineer has delivered. Grows only together with their sheet, never from code
REVIEWS_DELIVERED = 0


def test_there_are_enough_samples_of_each_category() -> None:
    samples = load_samples()  # also checks schema, file of each category and unique identifiers
    counts = Counter(sample.category for sample in samples)
    assert len(samples) >= MINIMUM_SAMPLES
    for category, (_, minimum) in FILES.items():
        assert counts[category] >= minimum, category
    questions = [sample.question for sample in samples]
    assert len(set(questions)) == len(questions)


def test_the_twelve_tools_appear_and_none_is_made_up() -> None:
    assert len(TOOLS) == 12
    used = {tool for sample in load_samples() for tool in sample.expected_tools}
    assert used == TOOLS
    assert {tool for control in load_controls() for tool in control.expected_tools} <= TOOLS


def test_the_expected_arguments_exist_in_the_contract_of_the_tool() -> None:
    for sample in [*load_samples(), *load_controls()]:
        for tool in sample.expected_arguments:
            text = (GOLDEN / f"{tool}.json").read_text(encoding="utf-8")
            for call in expected_calls(sample, tool):
                for name in call:
                    assert f'"{name}"' in text, f"{sample.id}: {tool} no tiene {name}"


def test_no_review_is_invented() -> None:
    reviewed = [sample.id for sample in load_samples() if sample.reviewed_by is not None]
    assert len(reviewed) == REVIEWS_DELIVERED, "solo un ingeniero civil con matrícula puede llenar reviewed_by"
    assert all(control.reviewed_by is None for control in load_controls())
    for line in (FOLDER / "datasets" / "shutdown.jsonl").read_text(encoding="utf-8").splitlines():
        assert "reviewed_by" in json.loads(line)  # always written, even when it is null


def _raw(**changes: object) -> dict[str, object]:
    return {
        "id": "CIE-001",
        "category": "cierre",
        "question": "¿Cuántos nodos quedan sin agua?",
        "expected_tools": ["task_status"],
        "expected_response_type": "respuesta",
        "expected_texts": ["J-1"],
        "expected_answer": "Uno: J-1",
        "source": "Prueba del esquema",
        "reviewed_by": None,
        **changes,
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"reviewed_by": {"role": "ingeniero", "date": "2026-01-01"}},
        {"reviewed_by": {"role": "ingeniero civil con matrícula", "date": "2026-01-01", "name": "Alguien"}},
        {"origin": "piloto"},
        {"expected_texts": []},
        {"expected_arguments": {"simulate_network": {}}},
        {"category": "aislamiento"},
        {"category": "seudonimizacion"},
        {"expected_answer": "Son {0} nodos"},
        {"id": "1"},
        {"surprise": 1},
    ],
)
def test_a_malformed_sample_is_rejected(changes: dict[str, object]) -> None:
    Sample.model_validate(_raw())
    with pytest.raises(ValidationError):
        Sample.model_validate(_raw(**changes))


def test_a_sample_cannot_omit_the_review_field() -> None:
    raw = _raw()
    del raw["reviewed_by"]
    with pytest.raises(ValidationError):
        Sample.model_validate(raw)


def test_a_valid_review_only_has_role_and_date() -> None:
    review = {"role": "ingeniero civil con matrícula", "date": "2026-01-31"}
    sample = Sample.model_validate(_raw(reviewed_by=review))
    assert sample.reviewed_by is not None
    assert sample.reviewed_by.date == date(2026, 1, 31)


def test_the_personal_data_are_visibly_fictitious() -> None:
    for sample in load_samples():
        for email in re.findall(r"\S+@\S+", sample.question):
            assert ".invalid" in email, sample.id
        assert not re.search(r"\bNIT\b", sample.question), sample.id


def test_the_sheet_of_the_engineer_matches_the_samples() -> None:
    assert SHEET.read_text(encoding="utf-8") == build(load_samples())


def test_the_bank_does_not_import_the_product() -> None:
    """It asks the running API, as any client would: importing it would measure something else."""
    for path in FOLDER.rglob("*.py"):
        if path.name in MAY_IMPORT_THE_PRODUCT:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                # ``from api.services.assistant import facts`` names the module in the second part
                names += [module] if module in SHARED_WITH_THE_PRODUCT else [f"{module}.{a.name}" for a in node.names]
            names = [name for name in names if name not in SHARED_WITH_THE_PRODUCT]
            assert not {name.split(".")[0] for name in names} & {"api", "core", "hydraulics", "src"}, path.name
            assert not any("seed_environment" in name for name in names), path.name


def test_references_are_replaced_and_keep_their_type() -> None:
    references = {"network": {"loma_alta": {"value": 7}}}
    assert resolve({"network_id": "{{network:loma_alta}}"}, references) == {"network_id": 7}
    assert resolve(["red {{network:loma_alta}}"], references) == ["red 7"]
    with pytest.raises(KeyError):
        resolve("{{network:otra}}", references)


def test_numbers_use_the_colombian_format() -> None:
    assert format_number(17250) == "17.250"
    assert format_number(-13.4) == "-13,4"
    assert format_number(1234.5678) == "1.234,568"
    assert format_number(0) == "0"
