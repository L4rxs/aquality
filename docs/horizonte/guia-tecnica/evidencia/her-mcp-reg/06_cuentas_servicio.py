"""Spike: verificador de cuentas de servicio para el SDK mcp 2.3.0 (TokenVerifier).

Simula la tabla cuentas_servicio del contrato E0: se guarda SOLO el SHA-256 del token.
En el producto, verify_token consulta cuentas_servicio en modo SISTEMA (antes de conocer la
organización, como el login) y descarta las revocadas.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass, field

from mcp.server.auth.provider import AccessToken


@dataclass
class CuentaServicio:
    id: int
    organizacion_id: int
    nombre: str
    alcances: list[str]
    token_sha256: str
    revocada: bool = False


@dataclass
class AlmacenCuentas:
    cuentas: list[CuentaServicio] = field(default_factory=list)

    def crear(self, organizacion_id: int, nombre: str, alcances: list[str]) -> tuple[CuentaServicio, str]:
        token = secrets.token_urlsafe(32)  # se muestra una sola vez; nunca se guarda en claro
        c = CuentaServicio(len(self.cuentas) + 1, organizacion_id, nombre, alcances,
                           hashlib.sha256(token.encode()).hexdigest())
        self.cuentas.append(c)
        return c, token


class VerificadorCuentaServicio:
    """Implementa el protocolo mcp.server.auth.provider.TokenVerifier."""

    def __init__(self, almacen: AlmacenCuentas) -> None:
        self.almacen = almacen

    async def verify_token(self, token: str) -> AccessToken | None:
        h = hashlib.sha256(token.encode()).hexdigest()
        for c in self.almacen.cuentas:
            if hmac.compare_digest(c.token_sha256, h) and not c.revocada:
                return AccessToken(
                    token="<no-se-propaga>",
                    client_id=f"cuenta_servicio:{c.id}",
                    scopes=list(c.alcances),
                    claims={"organizacion_id": c.organizacion_id},
                )
        return None
