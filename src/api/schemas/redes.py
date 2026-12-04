# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas de "Añadir red" (F25): confirmación de una importación y edición de la red."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PuntoControlIn(BaseModel):
    """Punto de control: un nodo del modelo (o su x, y) y su ubicación real en WGS84."""

    nodo: str | None = Field(None, description="Id del nodo del modelo (alternativa a x, y)")
    x: float | None = None
    y: float | None = None
    lon: float = Field(..., ge=-180, le=180)
    lat: float = Field(..., ge=-90, le=90)


class ConfirmarImportacion(BaseModel):
    """Decisión del usuario sobre el informe previo; solo entonces se crea o reemplaza la red."""

    nombre: str = Field(..., min_length=2, max_length=100)
    departamento: str | None = Field(None, max_length=100)
    poblacion: int | None = Field(None, gt=0, description="Población servida: elige la presión mínima del Art. 61")
    poblacion_desconocida: bool = Field(
        False, description="Confirmar que no se conoce la población (el Art. 61 queda 'no evaluado')"
    )
    crs: str | None = Field(None, description="Sistema elegido si el informe lo pide (p. ej. EPSG:3116)")
    puntos_control: list[PuntoControlIn] | None = Field(None, description="Para coordenadas locales (2 o más)")
    sin_mapa: bool = Field(False, description="Importar sin georreferenciar: la red no tendrá mapa")
    es_demostracion: bool = Field(False, description="Red de demostración (no es el modelo del operador)")
    red_existente_id: int | None = Field(None, description="Reemplazar ESTA red (elegida explícitamente)")
    confirmacion_texto: str | None = Field(None, description="Para reemplazar: el nombre exacto de la red")


class EditarRed(BaseModel):
    """Datos editables de una red después del alta."""

    poblacion: int | None = Field(None, gt=0)
    departamento: str | None = Field(None, max_length=100)
    es_demostracion: bool | None = None
