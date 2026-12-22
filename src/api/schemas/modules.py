# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Response models for the module launcher (shift board)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AttentionLevel = Literal["alarm", "warning", "notice", "no_data"]


class AttentionDetail(BaseModel):
    """One pending thing inside a module: what it is, where and since when."""

    title: str
    note: str | None = Field(default=None, description="Explicación en español; null si no hay más que decir")
    network: str | None = Field(default=None, description="Red a la que pertenece; null si no aplica")
    since: datetime | None = Field(default=None, description="Desde cuándo; null si no se conoce")


class AttentionItem(BaseModel):
    """One module that needs the operator's attention."""

    module: str = Field(description="Ruta del módulo sin la barra inicial, p. ej. 'telemetria'")
    level: AttentionLevel
    count: int | None = Field(default=None, description="Cuántos pendientes hay; null si no aplica")
    message: str = Field(description="Texto en español listo para mostrar")
    details: list[AttentionDetail] = Field(
        default_factory=list, description="Los primeros pendientes, lo más grave primero; el resto está en el módulo"
    )


class ModuleAttention(BaseModel):
    """What needs attention in the user's networks, most severe first."""

    network_id: int | None
    items: list[AttentionItem]
    unavailable: list[str] = Field(description="Módulos cuyo estado no se pudo consultar")
