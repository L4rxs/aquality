# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas de la calibración automática (carga de facturación y aprobación)."""

from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    """Respuesta al recibir CSV de facturación."""

    mensaje: str
    archivo: str
    registros: int
    municipio: str
    proximo_paso: str
    nota: str


class CalibracionResumen(BaseModel):
    """Item en el historial de calibraciones."""

    id: int
    municipio_id: int
    periodo: str  # "MM/AAAA"
    nodos_ajustados: int | None = None
    mae_antes: float | None = None
    mae_despues: float | None = None
    mejora_mae: str | None = None
    estado: str  # "exitoso" | "sospechoso" | "en_proceso"
    ejecutado_por: int | None = None
    fecha: str | None = None


class AprobarRequest(BaseModel):
    """Aprobación manual del candidato calibrado."""

    confirmar_sin_validacion: bool = Field(
        False,
        description=(
            "Obligatorio en true para aprobar una calibración 'calibrado_solo_facturacion' "
            "(sin mediciones de campo que la respalden)."
        ),
    )
    confirmacion_texto: str | None = Field(
        None,
        max_length=200,
        description=(
            "F6: frase escrita por quien aprueba un candidato sin validación de campo. "
            "Si llega, debe ser exactamente la de `frase_confirmacion` del detalle."
        ),
    )
