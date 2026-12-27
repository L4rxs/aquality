# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the SCADA remote control (valve operation orders)."""

from typing import Any

from pydantic import BaseModel, Field


class OperateValveRequest(BaseModel):
    """Solicitud para operar una válvula."""

    status: str = Field(
        ...,
        description="Estado deseado: 'open' o 'closed'",
        pattern="^(open|closed)$",
    )
    confirm: bool = Field(
        ...,
        description="Confirmación obligatoria del operador (debe ser true)",
    )
    network_code: str = Field(
        ...,
        description="Código de la red",
    )


class CommandResponse(BaseModel):
    """Respuesta de un comando SCADA."""

    id: int
    valve_id: str
    requested_status: str
    status: str
    is_high_risk: bool
    affected_nodes: int
    max_negative_delta: float | None = None
    prior_simulation: dict[str, Any] | None = None
    rejection_reason: str | None = None
    created_at: str
    simulated_at: str | None = None
    recorded_at: str | None = None


class ApproveCommandRequest(BaseModel):
    """Aprobación de una orden: contraseña de quien aprueba, pedida de nuevo (E0a)."""

    password: str = Field(..., min_length=1, max_length=200)


class RejectRequest(BaseModel):
    """Rechazo manual de una orden, con su motivo."""

    reason: str = Field(..., min_length=5, max_length=500)
