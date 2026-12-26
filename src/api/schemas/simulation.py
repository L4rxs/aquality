# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SimulationCreate(BaseModel):
    """Esquema para creación/lanzamiento de simulación."""

    network_id: int
    duration_hours: int | None = None


class SimulationOut(BaseModel):
    """Esquema de salida para el registro de una simulación."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    network_id: int
    timestamp: datetime
    duration_hours: int | None = None
    type: str | None = None
    inp_file: str | None = None
    parameters: Any | None = None
    simulated_nodes: int | None = None
    status: str | None = None
    error_message: str | None = None
    executed_at: datetime | None = None


class ResultOut(BaseModel):
    """Esquema de salida detallado para resultados horarios."""

    model_config = ConfigDict(from_attributes=True)

    node_id: str
    timestamp: datetime
    pressure: float | None = None
    demand: float | None = None
    quality: float | None = None
    water_age: float | None = None


class SimulationLaunched(BaseModel):
    """Respuesta al lanzar una simulación: el avance se consulta en `GET /tasks/{task_id}`."""

    message: str
    task_id: str
