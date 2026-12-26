# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from datetime import datetime

from pydantic import BaseModel


class NetworkBase(BaseModel):
    """Esquema base para Redes."""

    codigo: str
    nombre: str
    departamento: str | None = None
    poblacion: int | None = None
    activo: bool = True
    # F25: demonstration network (not the operator's model)
    es_demostracion: bool = False


class NetworkOut(NetworkBase):
    """Output schema for the networks read from the database."""

    id: int
    created_at: datetime | None = None
    # Aggregates for the dynamic UI (list_active): counts of active elements and geographic extent [minx, miny, maxx,
    # maxy] + centre [x, y].
    total_nodos: int = 0
    total_tuberias: int = 0
    bbox: list[float] | None = None
    centro: list[float] | None = None
    # F27 step 0A: version of the network's tiles (changes on each import)
    teselas_version: str | None = None

    class Config:
        from_attributes = True
