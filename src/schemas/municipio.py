from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class MunicipioBase(BaseModel):
    """Esquema base para Municipios."""
    codigo: str
    nombre: str
    departamento: Optional[str] = None
    poblacion: Optional[int] = None
    activo: bool = True

class MunicipioOut(MunicipioBase):
    """Esquema de salida para Municipios recuperados de la DB."""
    id: int
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True
