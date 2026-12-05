# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Aval profesional del conjunto de reglas (F27). Sin aval, los dictámenes dicen "reglas sin aval profesional"."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session


def aval_de_version(db: Session, reglas_version: str) -> dict[str, Any]:
    """Aval vigente de esa versión del conjunto de reglas. Todavía no hay avales: ninguna lo tiene."""
    return {"avalado": False, "reglas_version": reglas_version}
