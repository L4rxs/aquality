# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from pydantic import BaseModel, ConfigDict
from typing import Optional, List, Any
from datetime import datetime

class SimulacionCreate(BaseModel):
    """Esquema para creación/lanzamiento de simulación."""
    municipio_id: int
    duration_hours: Optional[int] = None

class SimulacionOut(BaseModel):
    """Esquema de salida para el registro de una simulación."""
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    municipio_id: int
    timestamp: datetime
    duracion_horas: Optional[int] = None
    tipo: Optional[str] = None
    archivo_inp: Optional[str] = None
    parametros: Optional[Any] = None
    nodos_simulados: Optional[int] = None
    estado: Optional[str] = None
    error_mensaje: Optional[str] = None
    ejecutada_en: Optional[datetime] = None

class ResultadoOut(BaseModel):
    """Esquema de salida detallado para resultados horarios."""
    model_config = ConfigDict(from_attributes=True)

    nodo_id: str
    timestamp: datetime
    presion: Optional[float] = None
    demanda: Optional[float] = None
    calidad: Optional[float] = None
    edad_agua: Optional[float] = None

class Message(BaseModel):
    """Esquema genérico para respuestas de operaciones (mensajes del sistema)."""
    message: str
