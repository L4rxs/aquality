# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Esquemas de autenticación: login, perfil, cambio de contraseña y desbloqueo."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TokenResponse(BaseModel):
    """Schema para respuesta de login exitoso."""

    access_token: str = Field(..., description="Token JWT Bearer (usar en header Authorization)")
    token_type: str = Field(default="bearer", description="Tipo de token (siempre 'bearer' para JWT)")
    expires_in: int = Field(
        default=1800, description="Tiempo de vida del token de acceso en segundos (30 min por defecto)"
    )
    user_info: dict[str, Any] = Field(..., description="Datos básicos del usuario autenticado")


class UserResponse(BaseModel):
    """Schema para perfil de usuario (GET /me)."""

    id: int
    username: str
    email: str | None
    nombre_completo: str | None
    rol_id: int
    rol_nombre: str
    ultimo_login: datetime | None
    debe_cambiar_password: bool = False
    # F13: organización del usuario (el mapa la usa para las teselas de todas sus redes)
    organizacion_id: int | None = None
    organizacion_nombre: str | None = None


class ChangePasswordRequest(BaseModel):
    """Cambio de contraseña del usuario autenticado."""

    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=100)


class DesbloqueoRequest(BaseModel):
    """Levantar el bloqueo de login de una IP o de un usuario."""

    tipo: str = Field(..., pattern="^(ip|usuario)$", description="ip o usuario")
    valor: str = Field(..., min_length=1, max_length=150)
