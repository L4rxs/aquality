# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Exact Pydantic response contracts for the 15 HTTP endpoints linked to Aquality tools (E2b, G-E2-06).

Every model mirrors the exact JSON payload already returned by its endpoint (including
empty-state and signed/unsigned union variants) so FastAPI preserves every key and type
without breaking the web UI or existing clients.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_serializer


class ShutdownEnqueuedOut(BaseModel):
    """Respuesta de ``POST /api/v1/scenarios/shutdown``."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    status: str
    network_id: int
    pipe_id: str


class ConfidenceSummaryOut(BaseModel):
    """Respuesta de ``GET /api/v1/network-elements/confidence/summary``."""

    model_config = ConfigDict(extra="forbid")

    network_id: int
    total_nodes: int
    count: dict[str, int]
    percentage: dict[str, float]
    field_validated_percentage: float
    computed_at: str | None = None
    band_assumptions: dict[str, Any] | None = None


class ConfidenceRecomputeOut(BaseModel):
    """Respuesta de ``POST /api/v1/network-elements/confidence/recompute``."""

    model_config = ConfigDict(extra="forbid")

    network_id: int
    count: dict[str, int]
    band_task_id: str


class SimulationResultRowOut(BaseModel):
    """Fila de resultado horario devuelta por ``GET /api/v1/simulations/{sim_id}/results``."""

    model_config = ConfigDict(extra="forbid")

    id: int
    network_id: int
    node_id: str
    simulation_id: int
    timestamp: datetime
    pressure: float | None = None
    demand: float | None = None
    quality: float | None = None
    water_age: float | None = None
    inflow: float | None = None
    level: float | None = None
    node_description: str | None = None

    @field_serializer("timestamp")
    def _serialize_timestamp(self, value: datetime) -> str:
        return value.isoformat()


class AuditRunSignatureOut(BaseModel):
    """Estado de firma del dictamen de una corrida de auditoría."""

    model_config = ConfigDict(extra="forbid")

    document_id: int
    status: str
    signature_hash: str | None = None
    rules_version: str | None = None
    signer: dict[str, Any] | None = None


class AuditFindingOut(BaseModel):
    """Hallazgo individual de una corrida de auditoría."""

    model_config = ConfigDict(extra="forbid")

    scenario: str | None = None
    rule_code: str | None = None
    article: str | None = None
    source_type: str | None = None
    severity: str | None = None
    element_type: str | None = None
    element_id: str | None = None
    value: float | None = None
    limit: float | None = None
    unit: str | None = None
    hour: float | None = None
    message: str | None = None
    lon: float | None = None
    lat: float | None = None


class AuditRunResultOut(BaseModel):
    """Respuesta de ``GET /api/v1/audits/projects/{pid}/runs/{run_id}``."""

    model_config = ConfigDict(extra="forbid")

    id: int
    status: str | None = None
    verdict: str | None = None
    fingerprint_sha256: str | None = None
    pdf_sha256: str | None = None
    hydraulic_mode: str | None = None
    scenarios: Any | None = None
    summary: Any | None = None
    error: str | None = None
    automatic_verdict: str | None = None
    exception: dict[str, Any] | None = None
    started_at: str | None = None
    completed_at: str | None = None
    signature: AuditRunSignatureOut | None = None
    findings: list[AuditFindingOut]


class AuditRuleOut(BaseModel):
    """Regla normativa u operativa devuelta por ``GET /api/v1/audits/rules``."""

    model_config = ConfigDict(extra="forbid")

    id: int
    code: str
    name: str
    regulation_reference: str | None = None
    article: str | None = None
    parameter: str | None = None
    scenario: str | None = None
    min_value: float | None = None
    max_value: float | None = None
    unit: str | None = None
    min_population: int | None = None
    max_population: int | None = None
    confirmation_status: str | None = None
    note: str | None = None
    is_active: bool
    version: int
    updated_by: int | None = None
    updated_at: str | None = None
    review_notice: str | None = None
    source_type: str | None = None
    quoted_text: str | None = None
    literal_text_checked: bool | None = None
    justification: str | None = None
    zone: str | None = None
    min_altitude_m: float | None = None
    max_altitude_m: float | None = None
    tolerances: dict[str, Any] | None = None


class AuditRulesListOut(BaseModel):
    """Respuesta de ``GET /api/v1/audits/rules``."""

    model_config = ConfigDict(extra="forbid")

    rules: list[AuditRuleOut]


class SignedDocumentVerificationOut(BaseModel):
    """Verificación pública de un documento firmado (``GET /api/v1/audits/verify/{fingerprint}``)."""

    model_config = ConfigDict(extra="forbid")

    is_valid: bool
    document: str
    title: str
    status: str
    signed_at: str
    signature_type: str
    signer: dict[str, Any]
    rules_version: str | None = None
    endorsed_rules: bool
    pdf_sha256: str | None = None
    signature_hash: str
    content_hash: str | None = None
    voided_at: str | None = None
    void_reason: str | None = None
    replaced_by: dict[str, Any] | None = None


class UnsignedOpinionVerificationOut(BaseModel):
    """Verificación pública de un dictamen aún sin firma electrónica."""

    model_config = ConfigDict(extra="forbid")

    signature_status: str
    signature_hash: str | None = None
    is_valid: bool
    audit_id: int
    project: str
    verdict: str | None = None
    issued_at: str | None = None
    pdf_sha256: str | None = None
    audited_file_sha256: str | None = None
    fingerprint_sha256: str


AuditVerificationOut = SignedDocumentVerificationOut | UnsignedOpinionVerificationOut


class NetworkImportOut(BaseModel):
    """Respuesta de ``GET /api/v1/networks/imports/{import_id}``."""

    model_config = ConfigDict(extra="forbid")

    id: str
    status: str
    file_name: str | None = None
    created_at: str
    network_id: int | None = None
    decision: dict[str, Any] | None = None
    report: dict[str, Any] | None = None
    task_id: str | None = None
    progress: dict[str, Any] | None = None
    error: str | None = None
    error_detail: dict[str, Any] | None = None
    analyzed_at: str | None = None


class FieldMetricsOut(BaseModel):
    """Respuesta de ``GET /api/v1/field-measurements/metrics``."""

    model_config = ConfigDict(extra="forbid")

    network_id: int
    measurements: int
    compared: int
    mae_mwc: float | None = None
    rmse_mwc: float | None = None
    bias_mwc: float | None = None
    measured_nodes: int
    total_nodes: int
    measured_nodes_percentage: float
    by_type: dict[str, int]
    pct_within_warning: float | None = None
    pct_within_alarm: float | None = None
    validation_thresholds: dict[str, Any]
    since: str | None = None
    until: str | None = None
    note: str


class TelemetryFusionPointOut(BaseModel):
    """Punto de comparación medido vs. simulado en ``GET /api/v1/telemetry/fusion/{node_id}``."""

    model_config = ConfigDict(extra="forbid")

    measured: float | None = None
    simulated: float | None = None
    delta: float | None = None
    time: str | None = None


class TelemetryFusionOut(BaseModel):
    """Respuesta de ``GET /api/v1/telemetry/fusion/{node_id}``."""

    model_config = ConfigDict(extra="forbid")

    data: list[TelemetryFusionPointOut]


class TelemetrySensorCardOut(BaseModel):
    """Tarjeta de sensor devuelta por ``GET /api/v1/telemetry/sensors``."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    type: str
    name: str
    unit: str
    value: float | None = None
    last_reading: str
    series: list[float | None]
    minimum_24h: float | None = None
    maximum_24h: float | None = None
    hourly_trend: float | None = None
    band: dict[str, Any]
    status: str
    lon: float | None = None
    lat: float | None = None


class TelemetrySensorsSummaryOut(BaseModel):
    """Respuesta de ``GET /api/v1/telemetry/sensors``."""

    model_config = ConfigDict(extra="forbid")

    no_data: bool
    message: str | None = None
    hours: list[str]
    sensors: list[TelemetrySensorCardOut]


class VisitNearbyNodeOut(BaseModel):
    """Nodo cercano agrupado en una sugerencia de visita."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    distance_m: float


class VisitSuggestionItemOut(BaseModel):
    """Punto sugerido de medición en ``GET /api/v1/visits/suggestions``."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    score: float
    reasons: list[dict[str, Any]]
    level: int | None = None
    lat: float | None = None
    lon: float | None = None
    nearby: list[VisitNearbyNodeOut]


class VisitSuggestionsOut(BaseModel):
    """Respuesta de ``GET /api/v1/visits/suggestions``."""

    model_config = ConfigDict(extra="forbid")

    network_id: int
    candidates: int
    suggestions: list[VisitSuggestionItemOut]
    nodes_with_band: int
    grouped: int
    criterion: str


class WaterBalanceNrwRowOut(BaseModel):
    """Registro de balance hídrico devuelto por ``GET /api/v1/water-balance/nrw``."""

    model_config = ConfigDict(extra="forbid")

    timestamp: str
    network: str
    inflow_ls: float | None = None
    billed_ls: float | None = None
    lost_ls: float | None = None
    nrw_pct: float | None = None
    technical_alert: bool
    simulated_min_demand_lps: float | None = None


class WaterBalanceNrwWithDataOut(BaseModel):
    """Respuesta con datos de ``GET /api/v1/water-balance/nrw``."""

    model_config = ConfigDict(extra="forbid")

    total: int
    nrw_limit_pct: float | None = None
    data: list[WaterBalanceNrwRowOut]


class WaterBalanceNrwEmptyOut(BaseModel):
    """Respuesta sin datos de ``GET /api/v1/water-balance/nrw``."""

    model_config = ConfigDict(extra="forbid")

    message: str
    nrw_limit_pct: float | None = None
    data: list[WaterBalanceNrwRowOut]


WaterBalanceNrwOut = WaterBalanceNrwWithDataOut | WaterBalanceNrwEmptyOut


class TaskStatusOut(BaseModel):
    """Respuesta de ``GET /api/v1/tasks/{task_id}``."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    state: str
    result: Any = None
    error: str | None = None
    progress: int | float = 0
    stage: str | None = None
    message: str | None = None
    started_at: str | None = None
    db_status: str | None = None
    attempts: int | None = None
