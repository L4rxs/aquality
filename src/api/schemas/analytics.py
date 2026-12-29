# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the analytics on measured telemetry (E1a: demand forecast)."""

from datetime import datetime

from pydantic import BaseModel, Field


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
    message: str | None = Field(None, description="Motivo cuando ningún sensor tiene pronóstico vigente")
    sensors: list[SensorForecast]


class ForecastRuns(BaseModel):
    network_id: int
    runs: list[ForecastRun]


class ForecastRequested(BaseModel):
    task_id: str
    message: str
