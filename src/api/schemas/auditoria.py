# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas de la auditoría de proyectos: empalmes y edición de reglas normativas."""

from pydantic import BaseModel, Field


class EmpalmesIn(BaseModel):
    """Empalmes con la red existente que confirma el ingeniero."""

    confirmados: list[str] = Field(..., description="IDs de nodos del proyecto cuyo empalme se confirma")
    demanda_reemplazada: list[str] | None = Field(
        None,
        description="F27b: nudos de la red existente cuya demanda atiende ahora el proyecto (no se cuenta dos veces); "
        "omitido deja la selección como estaba",
    )


class ReglaIn(BaseModel):
    """Ajuste de una regla normativa (umbrales, confirmación, artículo y nota)."""

    valor_min: float | None = None
    valor_max: float | None = None
    estado_confirmacion: str = Field(..., pattern="^(confirmado|pendiente_revision_ingeniero)$")
    articulo: str | None = Field(None, max_length=60)
    nota: str | None = Field(None, max_length=1000)
    activo: bool = True
