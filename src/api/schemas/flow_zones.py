# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Losses per stretch (E0n): requests and responses."""

import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints

ElementId = Annotated[str, Field(min_length=1, max_length=50)]
Interval = Literal[5, 10, 15, 20, 30, 60]


class ZoneMeter(BaseModel):
    """Macromedidor que rodea el tramo."""

    node_id: ElementId = Field(..., description="Nodo cuya lectura de caudal llega por telemetría")
    pipe_id: ElementId = Field(..., description="Tubería que mide")
    direction: Literal["in", "out"] = Field(..., description="Si esa agua entra al tramo o sale de él")
    reading_interval_min: Interval = Field(5, description="Cada cuántos minutos reporta el medidor")


class ZoneCreate(BaseModel):
    network_id: int = Field(..., ge=1)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    meters: list[ZoneMeter] = Field(..., min_length=1, max_length=20)


class ZoneCreated(BaseModel):
    id: int


class ToleranceUpdate(BaseModel):
    """Error de los medidores, como porcentaje del agua que entra. ``null`` la quita."""

    tolerance_pct: float | None = Field(..., ge=0, lt=100)


class ZoneMeterStatus(ZoneMeter):
    hours_without_data: int | None
    clock_offset_min: float | None = Field(
        ..., description="Solo si la hora de sus lecturas no coincide con su llegada"
    )


class HourBalance(BaseModel):
    start: dt.datetime
    inflow_lps: float | None
    outflow_lps: float | None
    consumption_lps: float | None
    loss_lps: float | None


class PeriodBalance(BaseModel):
    """Caudales medios del periodo; ``null`` en todos si falta una hora."""

    hours: int
    hours_with_data: int
    inflow_lps: float | None
    outflow_lps: float | None
    consumption_lps: float | None
    loss_lps: float | None
    loss_m3: float | None
    loss_pct: float | None


class DayBalance(PeriodBalance):
    date: dt.date


class ZoneBalance(BaseModel):
    id: int
    name: str
    state: Literal["loss", "within_tolerance", "negative", "no_tolerance", "no_data", "invalid"]
    problem: str | None
    tolerance_pct: float | None
    tolerance_set_by: str | None
    tolerance_set_at: dt.datetime | None
    nodes: int
    closed_boundaries: list[str]
    test_data: bool
    no_consumption: bool
    meters: list[ZoneMeterStatus]
    last_24h: PeriodBalance
    hourly: list[HourBalance]
    daily: list[DayBalance]


class NetworkFlowBalance(BaseModel):
    network_id: int
    until: dt.datetime
    consumption_simulated_at: dt.datetime | None
    zones: list[ZoneBalance]


class AvailableMeter(BaseModel):
    node_id: str
    pipes: list[str]


class AvailableMeters(BaseModel):
    network_id: int
    meters: list[AvailableMeter]


class ZonePipes(BaseModel):
    type: Literal["FeatureCollection"]
    features: list[dict[str, Any]]
