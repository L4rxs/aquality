# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the project audit: connections and editing of regulatory rules."""

from pydantic import BaseModel, Field


class ConnectionsIn(BaseModel):
    """Empalmes con la red existente que confirma el ingeniero."""

    confirmados: list[str] = Field(..., description="IDs de nodos del proyecto cuyo empalme se confirma")
    demanda_reemplazada: list[str] | None = Field(
        None,
        description="F27b: nudos de la red existente cuya demanda atiende ahora el proyecto (no se cuenta dos veces); "
        "omitido deja la selección como estaba",
    )


class RuleIn(BaseModel):
    """Ajuste de una regla normativa (umbrales, confirmación, artículo y nota)."""

    valor_min: float | None = None
    valor_max: float | None = None
    estado_confirmacion: str = Field(..., pattern="^(confirmado|pendiente_revision_ingeniero)$")
    articulo: str | None = Field(None, max_length=60)
    nota: str | None = Field(None, max_length=1000)
    activo: bool = True
    # F24c: required to change a regulatory requirement (admin only); it is written to the access log
    justificacion_cambio: str | None = Field(None, max_length=2000)


class ExceptionIn(BaseModel):
    """Excepción justificada del ingeniero firmante (F24c): justificación, mitigación y su contraseña."""

    justificacion: str = Field(..., min_length=20, max_length=4000)
    mitigacion: str = Field(..., min_length=20, max_length=4000)
    password: str = Field(..., min_length=1, max_length=200)
