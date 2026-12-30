# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the analytics on measured telemetry (E1a: demand forecast; E1b: possible leaks)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ForecastErrors(BaseModel):
    """Error de un modelo en las ventanas de validación; nulo si no se puede calcular (caudal en cero)."""

    mae: float | None = Field(None, description="Error absoluto medio, en L/s")
    smape: float | None = Field(None, description="Error porcentual simétrico medio, como fracción")
    wape: float | None = Field(None, description="Suma de errores sobre suma de caudal, como fracción")
    mase: float | None = Field(None, description="Error frente a repetir la semana anterior; menos de 1 es mejor")


class ForecastRun(BaseModel):
    """Corrida del pronóstico de un sensor: cómo se hizo y qué tan bien le fue en la validación."""

    id: int
    node_id: str
    data_source: str = Field(..., description="Siempre 'telemetria': caudal medido, nunca simulado")
    model: str = Field(..., description="Modelo publicado")
    baseline_model: str
    horizon_hours: int
    validation_windows: int
    mae: float = Field(..., description="Error absoluto medio del modelo publicado, en L/s")
    baseline_mae: float = Field(..., description="Error absoluto medio de repetir la semana anterior, en L/s")
    beats_baseline: bool = Field(..., description="Si el modelo publicado mejora repetir la semana anterior")
    message: str | None = None
    metrics: dict[str, ForecastErrors]
    observation_count: int
    observed_min: float
    observed_max: float
    data_from: datetime
    data_until: datetime
    random_seed: int
    versions: dict[str, str]
    created_at: datetime


class ForecastHour(BaseModel):
    timestamp: datetime = Field(..., description="Inicio de la hora, con zona horaria")
    demand_ls: float


class SensorForecast(BaseModel):
    node_id: str
    run: ForecastRun | None = None
    hours: list[ForecastHour]
    message: str | None = Field(None, description="Por qué no hay pronóstico, o que no supera la referencia")


class NetworkForecast(BaseModel):
    network_id: int
    is_available: bool
    analytics_enabled: bool = Field(False, description="Si el cálculo automático de analítica está encendido")
    message: str | None = Field(None, description="Motivo cuando ningún sensor tiene pronóstico vigente")
    sensors: list[SensorForecast]


class ForecastRuns(BaseModel):
    network_id: int
    runs: list[ForecastRun]


class ForecastRequested(BaseModel):
    task_id: str
    message: str


# ─── E1b: possible leaks ────────────────────────────────────────────────────


class UsedRule(BaseModel):
    """Regla con la que se evaluó, con el valor y la versión que tenía."""

    code: str
    min_value: float | None = None
    max_value: float | None = None
    version: int
    confirmation_status: str = Field(..., description="'pendiente_revision_ingeniero' hasta que se confirme")


class NightWindow(BaseModel):
    start_hour: int = Field(..., description="Hora de Colombia en que empieza la ventana, incluida")
    end_hour: int = Field(..., description="Hora de Colombia en que termina, sin incluirla")
    min_hours: int = Field(..., description="Horas medidas que necesita una noche")


class DetectionParameters(BaseModel):
    k: float
    h: float
    rules: list[UsedRule]
    window: NightWindow | None = Field(None, description="Solo en el caudal mínimo nocturno")


class DetectionBaseline(BaseModel):
    """Referencia del sensor. Nunca incluye los días evaluados."""

    model_config = ConfigDict(from_attributes=True)

    median: float
    sigma: float = Field(..., description="1,4826 por la desviación absoluta mediana")
    days: int
    since: date
    until: date


class EvaluatedPeriod(BaseModel):
    since: date
    until: date
    days: int


class DetectionEvidence(BaseModel):
    unit: str = Field(..., description="Unidad de la mediana, la desviación y el último valor")
    baseline: DetectionBaseline
    evaluation: EvaluatedPeriod
    last_value: float = Field(..., description="Caudal mínimo de la noche, o diferencia media diaria con el modelo")
    cusum: float
    first_day_over_limit: date | None = Field(None, description="Primer día seguido sobre el límite")
    model_sha256: str | None = Field(None, description="Huella del modelo con el que se comparó")


class Detection(BaseModel):
    """Evaluación guardada de un sensor en un día."""

    id: int
    node_id: str
    sensor_type: str = Field(..., description="'caudal' o 'presion'")
    method: str = Field(..., description="'cusum_mnf' (caudal nocturno) o 'cusum_residuo' (medido y modelo)")
    day: date = Field(..., description="Último día evaluado, en hora de Colombia")
    cusum: float
    cusum_h: float
    is_anomaly: bool = Field(..., description="Si la suma supera el límite: posible fuga, no confirmada")
    parameters: DetectionParameters
    evidence: DetectionEvidence
    created_at: datetime


class NotEvaluated(BaseModel):
    node_id: str
    sensor_type: str
    method: str
    reason: str


class Detections(BaseModel):
    network_id: int
    analytics_enabled: bool = Field(False, description="Si el cálculo automático de analítica está encendido")
    total: int
    detections: list[Detection]
    last_run_at: datetime | None = Field(None, description="Cuándo terminó la última detección de la red")
    not_evaluated: list[NotEvaluated] = Field(..., description="Sensores sin evaluar en la última detección")
    message: str | None = Field(None, description="Motivo cuando no se evaluó ningún sensor")


class NightFlow(BaseModel):
    night: date = Field(..., description="Fecha local de la madrugada")
    min_flow: float | None = Field(None, description="Menor media horaria de la ventana, en L/s; nulo si faltan horas")
    min_flow_at: datetime | None = None
    measured_hours: int
    required_hours: int
    window_start_hour: int
    window_end_hour: int
    reason: str | None = Field(None, description="Por qué la noche queda sin dato")
    cusum: float | None = Field(None, description="Suma acumulada; nula en la línea base y sin dato")


class SensorNightFlow(BaseModel):
    node_id: str
    baseline: DetectionBaseline | None = None
    is_over_limit: bool | None = Field(None, description="Nulo si no se evaluó")
    first_day_over_limit: date | None = None
    message: str | None = Field(None, description="Por qué no se evaluó el sensor")
    nights: list[NightFlow]


class NetworkNightFlow(BaseModel):
    network_id: int
    analytics_enabled: bool = Field(False, description="Si el cálculo automático de analítica está encendido")
    unit: str
    cusum_k: float | None = None
    cusum_h: float | None = None
    message: str | None = None
    sensors: list[SensorNightFlow]


# ─── E1c2: IPUF balance (aggregates without PII) ────────────────────────────


# What the columns admit, so an impossible figure is a clear 422 and not an error of the database
MAX_INTEGER = 2_147_483_647
MAX_BIGINT = 9_223_372_036_854_775_807
MAX_VOLUME_M3 = 1e12
MAX_SUBSCRIBERS = 100_000_000


class IpufBalanceCreate(BaseModel):
    """Datos agregados de un periodo para el balance IPUF (nunca filas por suscriptor)."""

    model_config = ConfigDict(extra="forbid")

    network_id: int = Field(..., ge=1, le=MAX_INTEGER)
    sector_id: int | None = Field(None, ge=1, le=MAX_INTEGER, description="Opcional: sector hidráulico de la misma red")
    period_start: date
    period_end: date
    inflow_m3: float = Field(
        ..., ge=0.001, le=MAX_VOLUME_M3, allow_inf_nan=False, description="Volumen de entrada por macromedición (m³)"
    )
    inflow_source: Literal["macromedicion"] = "macromedicion"
    billed_m3: float = Field(
        ..., ge=0, le=MAX_VOLUME_M3, allow_inf_nan=False, description="Volumen facturado agregado (m³)"
    )
    billed_subscribers: int = Field(
        ..., gt=0, le=MAX_SUBSCRIBERS, description="Número total de suscriptores facturados"
    )
    replaces_id: int | None = Field(
        None, ge=1, le=MAX_BIGINT, description="Registro anterior de la misma red que se corrige"
    )
    note: str | None = Field(None, max_length=1000)


class IpufBalance(BaseModel):
    """Registro guardado de balance IPUF agregado."""

    id: int
    network_id: int
    sector_id: int | None = None
    sector_name: str | None = None
    period_start: date
    period_end: date
    inflow_m3: float
    inflow_source: str
    billed_m3: float
    billed_subscribers: int
    ipuf: float | None = Field(None, description="Nulo mientras no se confirme la fórmula oficial")
    formula_version: str | None = None
    ipuf_reference: float | None = Field(None, description="Nulo hasta transcribir las reglas IPUF_REF_* oficiales")
    reference_rule: str | None = None
    replaces_id: int | None = None
    replaced_by_id: int | None = None
    is_current: bool
    note: str | None = None
    created_by: int
    created_at: datetime
    message: str


class IpufBalances(BaseModel):
    """Consulta de balances IPUF agregados de una red."""

    network_id: int
    analytics_enabled: bool = Field(False, description="Si el cálculo automático de analítica está encendido")
    formula_available: bool = False
    message: str
    balances: list[IpufBalance]
