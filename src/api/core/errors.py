# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Error de dominio de los servicios (F10a).

Los servicios de ``api/services/`` no dependen de FastAPI: cuando una regla de
negocio impide seguir, lanzan :class:`ErrorDeDominio` con el código HTTP que
corresponde, el mensaje en español y los datos extra que el cliente ya recibía
(``error_code``, ``sugerencia``…). ``api.core.problemas`` lo convierte en la
misma respuesta RFC 9457 que daba antes el ``HTTPException`` del router, así
que mover la lógica a un servicio no cambia el contrato de la API.
"""

from __future__ import annotations

from typing import Any


class ErrorDeDominio(Exception):
    """Regla de negocio incumplida, con su código HTTP y su mensaje para la persona."""

    def __init__(
        self,
        status: int,
        detalle: str,
        *,
        headers: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(detalle)
        self.status = status
        self.detalle = detalle
        self.headers = headers
        self.extra: dict[str, Any] = extra
