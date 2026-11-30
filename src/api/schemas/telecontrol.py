# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas del telecontrol SCADA (órdenes de operación de válvulas)."""

from typing import Any

from pydantic import BaseModel, Field


class OperarValvulaRequest(BaseModel):
    """Solicitud para operar una válvula."""

    estado: str = Field(
        ...,
        description="Estado deseado: 'open' o 'closed'",
        pattern="^(open|closed)$",
    )
    confirmar: bool = Field(
        ...,
        description="Confirmación obligatoria del operador (debe ser true)",
    )
    municipio_codigo: str = Field(
        default="cerete",
        description="Código del municipio",
    )


class ComandoResponse(BaseModel):
    """Respuesta de un comando SCADA."""

    id: int
    valvula_id: str
    estado_solicitado: str
    estado: str
    riesgo_alto: bool
    nodos_afectados: int
    delta_max_negativo: float | None = None
    simulacion_previa: dict[str, Any] | None = None
    motivo_rechazo: str | None = None
    creado_en: str
    simulado_en: str | None = None
    ejecutado_en: str | None = None


class RechazoRequest(BaseModel):
    """Rechazo manual de una orden, con su motivo."""

    motivo: str = Field(..., min_length=5, max_length=500)
