# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Schemas of the service accounts (E0c)."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class ServiceAccountIn(BaseModel):
    """Cuenta de servicio nueva, con la contraseña de quien la crea."""

    name: str = Field(..., min_length=3, max_length=100, description="Sistema que va a usar la clave")
    scopes: list[Literal["telemetria:escribir", "herramientas:leer", "herramientas:calcular"]] = Field(
        ...,
        min_length=1,
        max_length=3,
        description="Alcances permitidos para la clave: envío de telemetría o consulta y cálculo mediante herramientas MCP",
    )
    expires_at: AwareDatetime | None = Field(None, description="Vencimiento con zona horaria; sin él, no vence")
    password: str = Field(..., min_length=1, max_length=100, description="Contraseña de quien crea la cuenta")


class RevocationIn(BaseModel):
    """Motivo de la revocación y contraseña de quien la hace."""

    reason: str = Field(..., min_length=5, max_length=500)
    password: str = Field(..., min_length=1, max_length=100)
