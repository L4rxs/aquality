# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Module launcher: what needs attention right now. Logic lives in ``api.services.module_attention``."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.modules import ModuleAttention
from api.services import module_attention as svc

router = APIRouter(prefix="/modules", tags=["Módulos"])


@router.get("/attention", summary="Módulos que requieren atención")
def get_module_attention(
    network_id: int | None = Query(None, description="Red; sin ella, todas las redes del usuario"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> ModuleAttention:
    """Pendientes por módulo según el rol: solo lectura, sin cifras supuestas y con lo más grave primero."""
    return svc.module_attention(db, current_user["rol_nombre"], network_id)
