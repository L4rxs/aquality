# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Punto de entrada de la firma digital del PDF (F27). Por ahora la firma es solo electrónica."""

from __future__ import annotations

from typing import Any


def aplicar(ruta_pdf: str, firmante: dict[str, Any]) -> str:
    """Tipo de firma aplicado al PDF ya dibujado: ``electronica`` (sin certificado digital)."""
    return "electronica"
