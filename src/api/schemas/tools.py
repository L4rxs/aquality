# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Pydantic response schemas for the tools catalog and chained agent ledger endpoints (E2b, G-E2-06)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ToolCatalogItem(BaseModel):
    """Resumen de una herramienta registrada en el catálogo determinista."""

    model_config = ConfigDict(extra="forbid")

    name: str
    title: str
    description: str
    version: str
    scope: str
    level: str
    mode: str
    read_only: bool
    requires_approval: bool
    celery_task: str | None = None
    max_output_bytes: int


class ToolDetail(ToolCatalogItem):
    """Detalle completo de una herramienta con sus esquemas JSON de entrada y salida."""

    input_schema: dict[str, Any]
    output_schema: dict[str, Any]


class AgentLedgerEventOut(BaseModel):
    """Evento inmutable del registro encadenado de agentes (sin textos libres de preguntas)."""

    model_config = ConfigDict(extra="forbid")

    id: int
    chain_position: int
    execution_id: str
    event_type: str
    user_id: int | None = None
    service_account_id: int | None = None
    question_sha256: str | None = None
    tool_name: str | None = None
    tool_version: str | None = None
    idempotency_key: str | None = None
    input_sha256: str | None = None
    output_sha256: str | None = None
    is_error: bool
    model_profile: str | None = None
    rules_version: str | None = None
    model_version_id: int | None = None
    approval: dict[str, Any] | None = None
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    previous_fingerprint: str
    row_fingerprint: str


class AgentLedgerPage(BaseModel):
    """Página de eventos del registro de agentes con conteo total."""

    model_config = ConfigDict(extra="forbid")

    items: list[AgentLedgerEventOut]
    total: int
    limit: int
    offset: int


class AgentLedgerIssueOut(BaseModel):
    """Hallazgo de integridad detectado al verificar la cadena del registro de agentes."""

    model_config = ConfigDict(extra="forbid")

    chain_position: int | None = None
    row_id: int | None = None
    problem: str


class AgentLedgerVerificationOut(BaseModel):
    """Resultado de la verificación criptográfica de la cadena de la organización del usuario."""

    model_config = ConfigDict(extra="forbid")

    organization_id: int
    rows: int
    ok: bool
    issues: list[AgentLedgerIssueOut]
    head_position: int | None = None
    head_fingerprint: str | None = None
    verified_at: datetime
