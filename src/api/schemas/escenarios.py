# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas de entrada y salida de los escenarios what-if y del análisis de cierre."""

from typing import Any

from pydantic import BaseModel, Field


class ModificacionCreate(BaseModel):
    """Una modificación individual dentro del escenario."""

    tipo: str = Field(
        ...,
        description=(
            "Tipo: cerrar_valvula, abrir_valvula, cambiar_diametro, "
            "cambiar_rugosidad, agregar_demanda, quitar_demanda, "
            "cambiar_elevacion, cerrar_bomba"
        ),
    )
    elemento_id: str = Field(..., description="ID del elemento (nodo, tubería, válvula o bomba en EPANET)")
    parametros: dict[str, Any] = Field(
        default_factory=dict,
        description="Parámetros específicos según tipo (ej: {diametro_mm: 300})",
    )
    descripcion: str | None = Field(None, max_length=500, description="Descripción legible de la modificación")


class EscenarioCreate(BaseModel):
    """Payload para crear un nuevo escenario."""

    nombre: str = Field(..., min_length=3, max_length=200, description="Nombre del escenario")
    descripcion: str | None = Field(None, max_length=1000)
    municipio_codigo: str = Field("cerete", description="Código del municipio")
    modificaciones: list[ModificacionCreate] = Field(
        ..., min_length=1, description="Lista de modificaciones (mínimo 1)"
    )


class EscenarioResponse(BaseModel):
    """Respuesta al crear/listar escenarios."""

    id: int
    nombre: str
    descripcion: str | None = None
    municipio_codigo: str
    estado: str
    num_modificaciones: int
    creado_en: str
    simulado_en: str | None = None


class ModificacionResponse(BaseModel):
    """Detalle de una modificación."""

    tipo: str
    elemento_id: str
    parametros: dict[str, Any]
    descripcion: str | None = None


class EscenarioDetalleResponse(BaseModel):
    """Detalle completo de un escenario con resultados."""

    id: int
    nombre: str
    descripcion: str | None = None
    municipio_codigo: str
    estado: str
    modificaciones: list[ModificacionResponse]
    resultados: list[dict[str, Any]] | None = None
    resumen_resultados: dict[str, Any] | None = None
    notas_resultado: str | None = None
    creado_en: str
    simulado_en: str | None = None


class CierreRequest(BaseModel):
    """Tubería a cerrar en una red (``red_id`` es el id de la tabla municipios)."""

    red_id: int = Field(..., ge=1, description="Id de la red")
    tuberia_id: str = Field(..., min_length=1, max_length=50, description="Id EPANET de la tubería")
