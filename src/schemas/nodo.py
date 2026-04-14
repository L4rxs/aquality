from pydantic import BaseModel
from typing import Optional

class NodoBase(BaseModel):
    """Esquema base para Nodos de la red."""
    tipo: Optional[str] = None
    elevacion: Optional[float] = None
    descripcion: Optional[str] = None
    demanda_base: Optional[float] = None
    demanda_patron: Optional[str] = None
    calidad_entrada: Optional[float] = None
    activo: Optional[bool] = None

class NodoOut(NodoBase):
    """Esquema de salida para Nodos incluyendo posiciones y presión."""
    id: str
    municipio_id: int
    lon: Optional[float] = None
    lat: Optional[float] = None
    presion_actual: Optional[float] = None

    class Config:
        from_attributes = True
