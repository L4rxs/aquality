# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Dependencias inyectables de los routers FastAPI.

``get_db`` es la misma función de `api.core.database` (F10b: un solo acceso a
datos); se reexporta aquí porque los routers la importan desde ``api.deps``.
"""

from api.core.database import get_db

__all__ = ["get_db"]
