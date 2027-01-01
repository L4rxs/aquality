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


class FigureOut(BaseModel):
    """Cifra de la respuesta y el dato de la herramienta del que sale."""

    text: str
    value: float
    unit: str
    tool: str
    field: str


class ApprovalOut(BaseModel):
    """Llamada que espera una decisión: es exactamente lo que se ejecutaría."""

    id: UUID
    tool_name: str
    arguments: dict[str, Any]
    status: ApprovalStatus
    expires_at: datetime


class QuestionOut(BaseModel):
    """Estado de una pregunta. ``answer`` solo llega cuando todas sus cifras tienen respaldo."""

    id: UUID
    session_id: UUID
    status: QuestionStatus
    question: str
    answer: str | None
    reason: str | None
    message: str | None = Field(description="Explicación para la persona cuando no hay respuesta")
    figures: list[FigureOut]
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
