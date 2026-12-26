# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Input and output schemas of the what-if scenarios and the shutdown analysis."""

from typing import Any

from pydantic import BaseModel, Field


class ScenarioChangeCreate(BaseModel):
    """Una modificación individual dentro del escenario."""

    type: str = Field(
        ...,
        description=(
            "Tipo: cerrar_valvula, abrir_valvula, cambiar_diametro, "
            "cambiar_rugosidad, agregar_demanda, quitar_demanda, "
            "cambiar_elevacion, cerrar_bomba"
        ),
    )
    element_id: str = Field(..., description="ID del elemento (nodo, tubería, válvula o bomba en EPANET)")
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Parámetros específicos según tipo (ej: {diametro_mm: 300})",
    )
    description: str | None = Field(None, max_length=500, description="Descripción legible de la modificación")


class ScenarioCreate(BaseModel):
    """Payload para crear un nuevo escenario."""

    name: str = Field(..., min_length=3, max_length=200, description="Nombre del escenario")
    description: str | None = Field(None, max_length=1000)
    network_code: str = Field(..., description="Código de la red")
    changes: list[ScenarioChangeCreate] = Field(..., min_length=1, description="Lista de modificaciones (mínimo 1)")


class ScenarioResponse(BaseModel):
    """Respuesta al crear/listar escenarios."""

    id: int
    name: str
    description: str | None = None
    network_code: str
    status: str
    change_count: int
    created_at: str
    simulated_at: str | None = None


class ScenarioChangeResponse(BaseModel):
    """Detalle de una modificación."""

    type: str
    element_id: str
    parameters: dict[str, Any]
    description: str | None = None


class ScenarioDetailResponse(BaseModel):
    """Detalle completo de un escenario con resultados."""

    id: int
    name: str
    description: str | None = None
    network_code: str
    status: str
    changes: list[ScenarioChangeResponse]
    results: list[dict[str, Any]] | None = None
    results_summary: dict[str, Any] | None = None
    result_notes: str | None = None
    created_at: str
    simulated_at: str | None = None


class ShutdownRequest(BaseModel):
    """Tubería a cerrar en una red (``network_id`` es el id de la tabla ``networks``)."""

    network_id: int = Field(..., ge=1, description="Id de la red")
    pipe_id: str = Field(..., min_length=1, max_length=50, description="Id EPANET de la tubería")
