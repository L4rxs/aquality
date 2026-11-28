# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from pydantic import BaseModel
from typing import Optional, List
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
    # Agregados para UI dinamica (listar_activos): conteos de elementos
    # activos y encuadre geografico [minx, miny, maxx, maxy] + centro [x, y].
    total_nodos: int = 0
    total_tuberias: int = 0
    bbox: Optional[List[float]] = None
    centro: Optional[List[float]] = None

    class Config:
        from_attributes = True
