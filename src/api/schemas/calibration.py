# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the automatic calibration (billing upload and approval)."""

from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    """Respuesta al recibir CSV de facturación."""

    message: str
    file: str
    records: int
    network: str
    next_step: str
    note: str


class CalibrationSummary(BaseModel):
    """Item en el historial de calibraciones."""

    id: int
    network_id: int
    period: str  # "MM/AAAA"
    adjusted_nodes: int | None = None
    mae_before: float | None = None
    mae_after: float | None = None
    mae_improvement: str | None = None
    status: str  # "exitoso" | "sospechoso" | "en_proceso"
    executed_by: int | None = None
    date: str | None = None


class ApproveRequest(BaseModel):
    """Aprobación manual del candidato calibrado."""

    password: str = Field(
        ..., min_length=1, max_length=200, description="E0a: contraseña de quien aprueba, pedida de nuevo"
    )

    confirm_without_validation: bool = Field(
        False,
        description=(
            "Obligatorio en true para aprobar una calibración 'calibrado_solo_facturacion' "
            "(sin mediciones de campo que la respalden)."
        ),
    )
    confirmation_text: str | None = Field(
        None,
        max_length=200,
        description=(
            "F6: frase escrita por quien aprueba un candidato sin validación de campo. "
            "Si llega, debe ser exactamente la de `confirmation_phrase` del detalle."
        ),
    )
