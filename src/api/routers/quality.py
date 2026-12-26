# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Water quality (residual chlorine and water age). The logic lives in ``api.services.water_quality``."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import water_quality

router = APIRouter(prefix="/api/v1/quality", tags=["Calidad Agua"])


@router.get("/chlorine", response_model=None, summary="Obtener Calidad")
def get_quality(
    network_code: str = Query(..., description="Código red"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """Últimos resultados de cloro residual y edad del agua de la red."""
    return water_quality.chlorine_by_network(db, network_code)
