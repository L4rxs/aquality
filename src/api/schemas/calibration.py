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


class RoughnessRequested(BaseModel):
    task_id: str
    calibration_id: int = Field(..., description="Calibración nueva; la de demanda no cambia")
    message: str


class RoughnessErrors(BaseModel):
    """Error absoluto medio de presión de los tres modelos, contra las mismas mediciones."""

    points: int = Field(..., description="Puntos de medición de este lado")
    pairs: int | None = Field(None, description="Pares de punto y hora del día")
    active_mae_mwc: float = Field(..., description="Modelo activo, en mca")
    demand_mae_mwc: float = Field(..., description="Candidato de demanda del que parte, en mca")
    roughness_mae_mwc: float = Field(..., description="Candidato de rugosidad, en mca")


class RoughnessGroup(BaseModel):
    """Tuberías que comparten un factor de rugosidad."""

    name: str
    material: str | None = Field(
        None, description="Nulo si la tubería no tiene material o año: solo cuenta el diámetro"
    )
    decade: int | None = None
    min_diameter_mm: float
    max_diameter_mm: float
    pipe_count: int
    length_m: float
    min_factor: float
    max_factor: float
    factor: float = Field(..., description="Multiplica la C de Hazen-Williams; 1 si el grupo no es identificable")
    sensitivity_mwc: float | None = Field(None, description="Cambio de presión si la C baja 10 %, en mca")
    is_identifiable: bool = Field(..., description="Falso: no se calibró, porque estas mediciones no lo permiten")
    is_at_limit: bool
    note: str | None = None


class RoughnessGroups(BaseModel):
    calibration_id: int
    base_calibration_id: int
    status: str
    message: str | None = None
    warning: str | None = None
    fit: RoughnessErrors | None = Field(None, description="Mediciones con las que se ajustó; no deciden")
    holdout: RoughnessErrors | None = Field(None, description="Mediciones reservadas: con estas se juzga")
    holdout_points: list[str]
    seed: int | None = Field(None, description="Semilla de la separación entre ajuste y reservadas")
    noise_mwc: float | None = Field(None, description="Ruido del manómetro usado, en mca")
    required_improvement_mwc: float | None = Field(None, description="Mejora mínima para poder aprobar, en mca")
    groups: list[RoughnessGroup]
