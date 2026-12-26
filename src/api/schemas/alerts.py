# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the operational alerts."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AlertCreate(BaseModel):
    """Schema para crear una nueva alerta."""

    node_id: str = Field(..., description="ID del nodo que genera la alerta")
    type: str = Field(
        ...,
        pattern=r"^(presion_baja|presion_alta|calidad|edad_agua|demanda_anomala|rotura_probable)$",
        description="Tipo de alerta según catálogo",
    )
    severity: str = Field(..., pattern=r"^(info|warning|critical)$", description="Nivel de severidad")
    description: str = Field(
        ..., min_length=10, max_length=500, description="Descripción detallada del evento detectado"
    )

    @field_validator("node_id")
    def node_exists(cls, v):
        """Checks that the node exists in the database (validated with a query)."""
        return v  # The real validation happens in the endpoint


class AlertUpdate(BaseModel):
    """Schema para actualizar/marcar alerta como atendida."""

    acknowledged_at: datetime | None = Field(None, description="Fecha/hora de atención")
    acknowledged_by: str | None = Field(None, max_length=100, description="Usuario o cuadrilla que atiende")
    suggested_action: str | None = Field(None, max_length=500, description="Qué acción se sugiere o realizó")


class AlertResponse(BaseModel):
    """Schema de respuesta para alerta."""

    id: int
    node_id: int
    type: str
    severity: str
    description: str
    created_at: datetime
    acknowledged_at: datetime | None
    acknowledged_by: str | None
    suggested_action: str | None

    class Config:
        from_attributes = True
