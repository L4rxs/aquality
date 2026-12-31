# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Water balance (NRW): ``GET /api/v1/water-balance/nrw`` with an optional filter per network.

Protected with RBAC (admin, gerencia, ingeniero). The logic lives in
``api.services.water_balance``.
"""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.tool_endpoint_contracts import WaterBalanceNrwOut
from api.services import water_balance

router = APIRouter(prefix="/api/v1/water-balance", tags=["Balance Hídrico"])


@router.get("/nrw", response_model=WaterBalanceNrwOut, summary="Obtener Ianc")
def get_nrw(
    network_code: str = Query(None, description="Código red (ej: cerete)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Historial de IANC (Índice de Agua No Contabilizada).

    - Sin parámetro: últimos 48 registros de todas las redes.
    - Con ``network_code``: últimos 24 registros de esa red.
    """
    return water_balance.nrw_history(db, network_code)
