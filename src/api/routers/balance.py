# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Balance hídrico (IANC): ``GET /api/v1/balance/ianc`` con filtro opcional por red.

Protegido con RBAC (admin, gerencia, ingeniero). La lógica vive en
``api.services.balance_hidrico``.
"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import balance_hidrico

router = APIRouter(prefix="/api/v1/balance", tags=["Balance Hídrico"])


@router.get("/ianc", response_model=None)
def obtener_ianc(
    municipio: str = Query(None, description="Código municipio (ej: cerete)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Historial de IANC (Índice de Agua No Contabilizada).

    - Sin parámetro: últimos 48 registros de todas las redes.
    - Con ``municipio``: últimos 24 registros de esa red.
    """
    return balance_hidrico.historial_ianc(db, municipio)
