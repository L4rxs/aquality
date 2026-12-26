# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Water balance (NRW): ``GET /api/v1/balance/ianc`` with an optional filter per network.

Protected with RBAC (admin, gerencia, ingeniero). The logic lives in
``api.services.water_balance``.
"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import water_balance

router = APIRouter(prefix="/api/v1/balance", tags=["Balance Hídrico"])


@router.get("/ianc", response_model=None, summary="Obtener Ianc")
def get_nrw(
    red_codigo: str = Query(None, description="Código red (ej: cerete)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Historial de IANC (Índice de Agua No Contabilizada).

    - Sin parámetro: últimos 48 registros de todas las redes.
    - Con ``red_codigo``: últimos 24 registros de esa red.
    """
    return water_balance.nrw_history(db, red_codigo)
