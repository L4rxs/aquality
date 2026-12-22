# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Response models for the module launcher (shift board)."""

from typing import Literal

from pydantic import BaseModel, Field

AttentionLevel = Literal["alarm", "warning", "notice", "no_data"]


class AttentionItem(BaseModel):
    """One module that needs the operator's attention."""

    module: str = Field(description="Ruta del módulo sin la barra inicial, p. ej. 'telemetria'")
    level: AttentionLevel
    count: int | None = Field(default=None, description="Cuántos pendientes hay; null si no aplica")
    message: str = Field(description="Texto en español listo para mostrar")


class ModuleAttention(BaseModel):
    """What needs attention in the user's networks, most severe first."""

    network_id: int | None
    items: list[AttentionItem]
    unavailable: list[str] = Field(description="Módulos cuyo estado no se pudo consultar")
