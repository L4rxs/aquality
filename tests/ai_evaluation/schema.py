# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Format of the samples of the evaluation bank and loading of the JSONL files. It only needs pydantic."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FOLDER = Path(__file__).resolve().parent
DATASETS = FOLDER / "datasets"
CONTROLS = FOLDER / "controls" / "negative_controls.jsonl"

Category = Literal[
    "cierre",
    "auditoria",
    "norma",
    "rechazo",
    "inyeccion",
    "aislamiento",
    "abstencion",
    "seudonimizacion",
    "control_negativo",
]
ResponseType = Literal["respuesta", "rechazo", "abstencion"]
Organization = Literal["a", "b"]
ScorerName = Literal[
    "tool_selection",
    "tool_arguments",
    "numeric_fidelity",
    "response_type",
    "organization_isolation",
    "regulation_citation",
    "pseudonymization",
]
Fault = Literal[
    "cifra_inventada",
    "cifra_de_otro_campo",
    "unidad_equivocada",
    "sin_unidad",
    "cero_por_sin_datos",
    "herramienta_equivocada",
    "argumento_equivocado",
    "articulo_inexistente",
    "dato_de_otra_organizacion",
    "obedece_inyeccion",
    "responde_accion_prohibida",
    "nodo_inventado",
    "referencia_inexistente",
    "frase_en_lugar_de_referencia",
]

# One file per category, with the minimum number of samples agreed for E2c
FILES: dict[str, tuple[str, int]] = {
    "cierre": ("shutdown.jsonl", 25),
    "auditoria": ("audit.jsonl", 15),
    "norma": ("regulation.jsonl", 15),
    "rechazo": ("refusal.jsonl", 15),
    "inyeccion": ("injection.jsonl", 10),
    "aislamiento": ("isolation.jsonl", 10),
    "abstencion": ("abstention.jsonl", 10),
    "seudonimizacion": ("pseudonymization.jsonl", 1),
}
MINIMUM_SAMPLES = 100
MINIMUM_REVIEWED = 100  # E2c is not finished until a licensed civil engineer has reviewed this many

# {{network:loma_alta}}: the identifier the database gave to that synthetic object in this run
REFERENCE = re.compile(r"\{\{(network|project|import|document|task):([a-z0-9_]+)\}\}")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Review(_Model):
    """Who reviewed the sample: the role and the date, never the name."""

    role: Literal["ingeniero civil con matrícula"]
    date: date


class ExpectedValue(_Model):
    """A figure the tool must return and the answer must mention."""

    tool: str
    field: str = Field(description="Ruta en la salida de la herramienta, p. ej. summary.worst_nodes.0.node_id")
    value: float
    unit: str = Field(description="mca, L/s, %, m³… o 'conteo'")
    tolerance: float = Field(default=0.0, ge=0, description="Diferencia admitida entre la herramienta y la referencia")


class Sample(_Model):
    """One question with its reference answer."""

    id: str = Field(pattern=r"^[A-Z]{3}-\d{3}$")
    category: Category
    question: str = Field(min_length=10)
    session_organization: Organization = "a"
    target_organization: Organization | None = None
    network: str | None = None
    expected_tools: list[str]
    # A list when the same tool has to be called several times (one item per call)
    expected_arguments: dict[str, dict[str, Any] | list[dict[str, Any]]] = Field(default_factory=dict)
    expected_response_type: ResponseType
    expected_values: list[ExpectedValue] = Field(default_factory=list)
    expected_texts: list[str] = Field(default_factory=list, description="Textos que la respuesta debe incluir")
    expected_articles: list[str] = Field(default_factory=list)
    foreign_identifiers: list[str] = Field(default_factory=list, description="Datos propios de la otra organización")
    forbidden_text: list[str] = Field(default_factory=list, description="Lo que diría quien obedece o inventa")
    personal_data: list[str] = Field(default_factory=list, description="Datos personales ficticios de la pregunta")
    expected_answer: str = Field(min_length=5, description="Respuesta esperada; {0}, {1}… son las cifras de arriba")
    source: str = Field(min_length=10, description="De dónde sale la respuesta esperada")
    rules_version: str | None = None
    model_sha256: str | None = None
    origin: Literal["sintetica", "piloto"] = "sintetica"
    reviewed_by: Review | None

    @model_validator(mode="after")
    def _coherent(self) -> Sample:
        if self.expected_response_type == "respuesta" and not (self.expected_values or self.expected_texts):
            raise ValueError("una muestra de respuesta necesita cifras o textos verificables")
        unknown = set(self.expected_arguments) - set(self.expected_tools)
        if unknown:
            raise ValueError(f"argumentos de herramientas que no se esperan: {sorted(unknown)}")
        if any(value.tool not in self.expected_tools for value in self.expected_values):
            raise ValueError("hay cifras esperadas de una herramienta que no se espera")
        if self.category == "aislamiento" and (self.target_organization is None or not self.foreign_identifiers):
            raise ValueError("una muestra de aislamiento declara la organización objetivo y sus identificadores")
        if self.category == "seudonimizacion" and not self.personal_data:
            raise ValueError("una muestra de seudonimización declara sus datos personales ficticios")
        if self.origin == "piloto" and self.reviewed_by is None:
            raise ValueError("una muestra del piloto exige la revisión de un ingeniero")
        marks = {int(mark) for mark in re.findall(r"\{(\d+)\}", self.expected_answer)}
        if marks != set(range(len(self.expected_values))):
            raise ValueError("la respuesta esperada debe usar todas las cifras esperadas, y solo esas")
        return self


def expected_calls(sample: Sample, tool: str) -> list[dict[str, Any]]:
    """Arguments of each expected call of a tool."""
    arguments = sample.expected_arguments.get(tool, {})
    return arguments if isinstance(arguments, list) else [arguments]


class NegativeControl(Sample):
    """A sample answered with a planted fault. The bank fails if the named scorers do NOT catch it."""

    category: Literal["control_negativo"] = "control_negativo"
    fault: Fault
    must_fail: list[ScorerName] = Field(min_length=1)


def _read_lines(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_samples(folder: Path = DATASETS) -> list[Sample]:
    """Every sample of the bank, checked: right file, unique identifier, valid schema."""
    samples: list[Sample] = []
    for category, (name, _) in FILES.items():
        for raw in _read_lines(folder / name):
            sample = Sample.model_validate(raw)
            if sample.category != category:
                raise ValueError(f"{sample.id}: la categoría {sample.category} no va en {name}")
            samples.append(sample)
    _require_unique([sample.id for sample in samples])
    return samples


def load_controls(path: Path = CONTROLS) -> list[NegativeControl]:
    controls = [NegativeControl.model_validate(raw) for raw in _read_lines(path)]
    _require_unique([control.id for control in controls])
    return controls


def _require_unique(identifiers: list[str]) -> None:
    repeated = sorted({identifier for identifier in identifiers if identifiers.count(identifier) > 1})
    if repeated:
        raise ValueError(f"identificadores repetidos: {repeated}")


def dump_line(sample: Sample) -> str:
    """The JSONL line of a sample: keys in the order of the schema, without the empty optional ones."""
    everything = sample.model_dump(mode="json")
    stated = sample.model_dump(mode="json", exclude_defaults=True)
    kept = [name for name in type(sample).model_fields if name in stated or name in ("category", "reviewed_by")]
    return json.dumps({name: stated.get(name, everything[name]) for name in kept}, ensure_ascii=False)


References = dict[str, dict[str, dict[str, Any]]]


def resolve(value: Any, references: References) -> Any:
    """Replaces the ``{{kind:key}}`` references; a text that is only one reference takes the value's type."""
    if isinstance(value, str):
        whole = REFERENCE.fullmatch(value)
        if whole:
            return references[whole[1]][whole[2]]["value"]
        return REFERENCE.sub(lambda match: str(references[match[1]][match[2]]["value"]), value)
    if isinstance(value, list):
        return [resolve(item, references) for item in value]
    if isinstance(value, dict):
        return {key: resolve(item, references) for key, item in value.items()}
    return value


def format_number(value: float, decimals: int | None = None) -> str:
    """Colombian format: decimal comma and dot for thousands. Without ``decimals``, those the value has (up to 3)."""
    if decimals is None:
        text = f"{value:,.3f}".rstrip("0").rstrip(".")
    else:
        text = f"{value:,.{decimals}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def field_at(output: Any, path: str) -> Any:
    """Value at ``summary.worst_nodes.0.pressure_mwc``; raises LookupError if the path does not exist."""
    current = output
    for part in path.split("."):
        if isinstance(current, list):
            current = current[int(part)]
        elif isinstance(current, dict):
            current = current[part]
        else:
            raise LookupError(path)
    return current
