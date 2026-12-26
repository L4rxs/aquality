# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SimulacionCreate(BaseModel):
    """Esquema para creación/lanzamiento de simulación."""

    red_id: int
    duration_hours: int | None = None


class SimulacionOut(BaseModel):
    """Esquema de salida para el registro de una simulación."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    red_id: int
    timestamp: datetime
    duracion_horas: int | None = None
    tipo: str | None = None
    archivo_inp: str | None = None
    parametros: Any | None = None
    nodos_simulados: int | None = None
    estado: str | None = None
    error_mensaje: str | None = None
    ejecutada_en: datetime | None = None


class ResultadoOut(BaseModel):
    """Esquema de salida detallado para resultados horarios."""

    model_config = ConfigDict(from_attributes=True)

    nodo_id: str
    timestamp: datetime
    presion: float | None = None
    demanda: float | None = None
    calidad: float | None = None
    edad_agua: float | None = None


class SimulacionLanzada(BaseModel):
    """Respuesta al lanzar una simulación: el avance se consulta en `GET /tareas/{task_id}`."""

    message: str
    task_id: str
