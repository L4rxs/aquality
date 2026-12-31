# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Tool ``telemetry_series``: hourly telemetry summaries and optional single-node series."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from api.core.tool_session import organization_session
from api.services import ai_telemetry
from api.services.tools.base import PG_INT4_MAX, Classification, ToolDefinition, ToolInput, ToolOutput
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance, network_provenance_info

TOOL_NAME = "telemetry_series"
TOOL_VERSION = "1.0.0"
MAX_SERIES_POINTS = 168
MAX_SENSORS = 50


class TelemetrySeriesInput(ToolInput):
    """Input parameters for ``telemetry_series``."""

    network_id: int = Field(..., ge=1, le=PG_INT4_MAX, description="Identificador de la red")
    measurement_type: Literal["presion", "caudal", "cloro"] = Field(
        default="presion",
        description="Tipo de variable de telemetría (presion, caudal o cloro)",
    )
    days: int = Field(default=7, ge=1, le=90, description="Ventana de consulta en días (1 a 90)")
    node_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=120,
        description="Si se indica, devuelve también la serie horaria acotada de ese sensor",
    )


class SensorSummaryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    node_id: str
    hours: int
    min_value: float
    mean_value: float
    max_value: float
    latest_value: float
    latest_at: datetime


class HourlyPointItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hour: datetime
    value: float


class TelemetrySeriesOutput(ToolOutput):
    """Aggregated telemetry summary per sensor and optional bounded hourly series."""

    network_id: int
    measurement_type: str
    days: int
    total_sensors: int
    detection_available: bool
    forecast_available: bool
    sensors: list[SensorSummaryItem]
    node_series: list[HourlyPointItem] | None = None
    series_truncated: bool = False


def _execute(inp: TelemetrySeriesInput, organization_id: int) -> TelemetrySeriesOutput:
    with organization_session(organization_id) as db:
        meta = network_provenance_info(db, inp.network_id, require_model=False)
        status = ai_telemetry.telemetry_status(db, inp.network_id)
        series_map = ai_telemetry.hourly_series(db, inp.network_id, inp.measurement_type, inp.days)

        seeded_flag = bool(
            db.execute(
                text("""
                SELECT EXISTS (
                    SELECT 1
                      FROM telemetry_averages
                     WHERE network_id = :network
                       AND sensor_type = :kind
                       AND window_start >= NOW() - make_interval(days => :days)
                       AND samples = -1
                )
            """),
                {"network": inp.network_id, "kind": inp.measurement_type, "days": inp.days},
            ).scalar()
        )

        summaries: list[SensorSummaryItem] = []
        latest_ts: datetime | None = None
        for nid in sorted(series_map.keys()):
            pts = series_map[nid]
            if not pts:
                continue
            vals = [v for _, v in pts]
            last_dt, last_val = pts[-1]
            if latest_ts is None or last_dt > latest_ts:
                latest_ts = last_dt
            summaries.append(
                SensorSummaryItem(
                    node_id=str(nid),
                    hours=len(pts),
                    min_value=round(min(vals), 4),
                    mean_value=round(sum(vals) / len(vals), 4),
                    max_value=round(max(vals), 4),
                    latest_value=round(last_val, 4),
                    latest_at=last_dt,
                )
            )

        node_series: list[HourlyPointItem] | None = None
        truncated = False
        if inp.node_id is not None:
            pts = series_map.get(inp.node_id, [])
            truncated = len(pts) > MAX_SERIES_POINTS
            tail = pts[-MAX_SERIES_POINTS:]
            node_series = [HourlyPointItem(hour=dt, value=round(val, 4)) for dt, val in tail]

        classification: Classification = "medido"
        note: str | None = None
        if not summaries:
            classification, note = "sin_datos", "Sin datos: no hay lecturas de esa variable en la ventana consultada."
        elif seeded_flag:
            classification = "estimado"
            note = "Incluye telemetría de prueba sembrada (samples = -1); no corresponde a mediciones reales."
        prov = build_provenance(
            tool_name=TOOL_NAME,
            tool_version=TOOL_VERSION,
            classification=classification,
            engine_version=SQL_ENGINE_VERSION,
            model_version_id=meta["model_version_id"],
            model_sha256=meta["model_sha256"],
            data_until=latest_ts,
            is_demo_network=meta["is_demo"],
            contains_seeded_telemetry=seeded_flag,
            note=note,
        )
        return TelemetrySeriesOutput(
            network_id=inp.network_id,
            measurement_type=inp.measurement_type,
            days=inp.days,
            total_sensors=len(summaries),
            detection_available=bool(status["detection"]["is_available"]),
            forecast_available=bool(status["forecast"]["is_available"]),
            sensors=summaries[:MAX_SENSORS],
            node_series=node_series,
            series_truncated=truncated,
            provenance=prov,
        )


DEFINITION = ToolDefinition(
    name=TOOL_NAME,
    title="Consultar series y cobertura de telemetría",
    description=(
        "Devuelve el resumen horario por sensor (mínimo, media, máximo, último valor) y el estado de "
        "disponibilidad para detección y pronóstico; si se indica node_id, devuelve hasta 168 horas recientes. "
        "Rotula explícitamente si existen lecturas sembradas de prueba (samples = -1)."
    ),
    version=TOOL_VERSION,
    input_model=TelemetrySeriesInput,
    output_model=TelemetrySeriesOutput,
    scope="herramientas:leer",
    level="A1",
    mode="sincrona",
    read_only=True,
    requires_approval=False,
    execute=_execute,
)
