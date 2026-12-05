# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from datetime import datetime

from pydantic import BaseModel


class MunicipioBase(BaseModel):
    """Esquema base para Municipios."""

    codigo: str
    nombre: str
    departamento: str | None = None
    poblacion: int | None = None
    activo: bool = True
    # F25: red de demostración (no es el modelo del operador)
    es_demostracion: bool = False


class MunicipioOut(MunicipioBase):
    """Esquema de salida para Municipios recuperados de la DB."""

    id: int
    created_at: datetime | None = None
    # Agregados para UI dinamica (listar_activos): conteos de elementos
    # activos y encuadre geografico [minx, miny, maxx, maxy] + centro [x, y].
    total_nodos: int = 0
    total_tuberias: int = 0
    bbox: list[float] | None = None
    centro: list[float] | None = None
    # Paso 0A de F27: versión de las teselas de la red (cambia en cada importación)
    teselas_version: str | None = None

    class Config:
        from_attributes = True
