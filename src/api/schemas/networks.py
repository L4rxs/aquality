# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of "Add network" (F25): confirming an import and editing the network."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ControlPointIn(BaseModel):
    """Punto de control: un nodo del modelo (o su x, y) y su ubicación real en WGS84."""

    node: str | None = Field(None, description="Id del nodo del modelo (alternativa a x, y)")
    x: float | None = None
    y: float | None = None
    lon: float = Field(..., ge=-180, le=180)
    lat: float = Field(..., ge=-90, le=90)


class ConfirmImport(BaseModel):
    """Decisión del usuario sobre el informe previo; solo entonces se crea o reemplaza la red."""

    name: str = Field(..., min_length=2, max_length=100)
    department: str | None = Field(None, max_length=100)
    population: int | None = Field(None, gt=0, description="Población servida: elige la presión mínima del Art. 61")
    population_unknown: bool = Field(
        False, description="Confirmar que no se conoce la población (el Art. 61 queda 'no evaluado')"
    )
    crs: str | None = Field(None, description="Sistema elegido si el informe lo pide (p. ej. EPSG:3116)")
    control_points: list[ControlPointIn] | None = Field(None, description="Para coordenadas locales (2 o más)")
    without_map: bool = Field(False, description="Importar sin georreferenciar: la red no tendrá mapa")
    is_demo: bool = Field(False, description="Red de demostración (no es el modelo del operador)")
    existing_network_id: int | None = Field(None, description="Reemplazar ESTA red (elegida explícitamente)")
    confirmation_text: str | None = Field(None, description="Para reemplazar: el nombre exacto de la red")


class EditNetwork(BaseModel):
    """Datos editables de una red después del alta."""

    population: int | None = Field(None, gt=0)
    department: str | None = Field(None, max_length=100)
    is_demo: bool | None = None
