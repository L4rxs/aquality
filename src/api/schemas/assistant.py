# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the assistant (E3a)."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

MAX_QUESTION_CHARACTERS = 2000

QuestionStatus = Literal["en_cola", "en_curso", "espera_aprobacion", "respondida", "bloqueada", "fallida"]
ApprovalStatus = Literal["pendiente", "aprobada", "rechazada", "vencida"]


def _printable(value: str) -> str:
    """Without control or invisible characters: the database rejects some, and others hide instructions."""
    if not all(char.isprintable() or char in "\n\t" for char in value):
        raise ValueError("El texto tiene caracteres de control")
    return value


class QuestionIn(BaseModel):
    """Pregunta a la sesión. El texto se guarda solo en la sesión y se borra con ella."""

    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=3, max_length=MAX_QUESTION_CHARACTERS),
        AfterValidator(_printable),
    ]


class DecisionIn(BaseModel):
    """Decisión sobre una aprobación, con la contraseña de quien decide."""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["aprobar", "rechazar"]
    password: str = Field(..., min_length=1, max_length=100)


class RetentionIn(BaseModel):
    """Días que la organización conserva las sesiones."""

    model_config = ConfigDict(extra="forbid")

    retention_days: int = Field(..., ge=30, le=365)


class RetentionOut(BaseModel):
    retention_days: int


class FactOut(BaseModel):
    """Dato de la respuesta, escrito por Aquality, y el campo de la herramienta del que sale."""

    reference: str
    context: str = Field(description="De qué trata: el cierre, la regla o el documento")
    element: str | None = Field(description="Nodo o tanque; vacío si el dato es de toda la consulta")
    meaning: str
    value: float | str | None = Field(description="Valor de la herramienta, con su signo; vacío es «Sin datos»")
    unit: str | None = Field(description="Vacía en los conteos y en los datos que no son cifras")
    display: str = Field(description="El valor como se le escribe a la persona")
    text: str = Field(description="El dato completo: elemento, significado, valor y unidad")
    tool: str
    field: str


class FigureOut(FactOut):
    """Dato que es una cifra."""

    value: float


class ApprovalOut(BaseModel):
    """Llamada que espera una decisión: es exactamente lo que se ejecutaría."""

    id: UUID
    tool_name: str
    arguments: dict[str, Any]
    status: ApprovalStatus
    expires_at: datetime


class QuestionOut(BaseModel):
    """Estado de una pregunta. ``answer`` solo llega cuando todos sus datos salieron de las herramientas."""

    id: UUID
    session_id: UUID
    status: QuestionStatus
    question: str
    answer: str | None
    reason: str | None
    message: str | None = Field(description="Explicación para la persona cuando no hay respuesta")
    facts: list[FactOut] = Field(description="Los datos de la respuesta, en el mismo orden del texto")
    figures: list[FigureOut] = Field(description="De esos datos, los que son cifras")
    sources: list[dict[str, Any]]
    approvals: list[ApprovalOut]
    created_at: datetime
    completed_at: datetime | None


class SessionOut(BaseModel):
    id: UUID
    created_at: datetime
    expires_at: datetime = Field(description="Fecha en que la sesión se borra sola")
    question_count: int
    title: str | None = Field(description="Comienzo de la primera pregunta")


class SessionsOut(BaseModel):
    sessions: list[SessionOut]


class SessionDetailOut(BaseModel):
    id: UUID
    created_at: datetime
    expires_at: datetime
    questions: list[QuestionOut]


class DecisionOut(BaseModel):
    id: UUID
    question_id: UUID
    status: ApprovalStatus
