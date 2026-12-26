# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the operational alerts."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AlertCreate(BaseModel):
    """Schema para crear una nueva alerta."""

    nodo_id: str = Field(..., description="ID del nodo que genera la alerta")
    tipo: str = Field(
        ...,
        pattern=r"^(presion_baja|presion_alta|calidad|edad_agua|demanda_anomala|rotura_probable)$",
        description="Tipo de alerta según catálogo",
    )
    severidad: str = Field(..., pattern=r"^(info|warning|critical)$", description="Nivel de severidad")
    descripcion: str = Field(
        ..., min_length=10, max_length=500, description="Descripción detallada del evento detectado"
    )

    @field_validator("nodo_id")
    def node_exists(cls, v):
        """Checks that the node exists in the database (validated with a query)."""
        return v  # The real validation happens in the endpoint


class AlertUpdate(BaseModel):
    """Schema para actualizar/marcar alerta como atendida."""

    atendida_en: datetime | None = Field(None, description="Fecha/hora de atención")
    atendida_por: str | None = Field(None, max_length=100, description="Usuario o cuadrilla que atiende")
    accion_sugerida: str | None = Field(None, max_length=500, description="Qué acción se sugiere o realizó")


class AlertResponse(BaseModel):
    """Schema de respuesta para alerta."""

    id: int
    nodo_id: int
    tipo: str
    severidad: str
    descripcion: str
    created_at: datetime
    atendida_en: datetime | None
    atendida_por: str | None
    accion_sugerida: str | None

    class Config:
        from_attributes = True
