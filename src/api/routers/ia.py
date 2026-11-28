# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Estado de la IA por red (F5).

`GET /api/v1/ia/estado?red_id=` dice si la detección de anomalías y el
pronóstico tienen telemetría real suficiente. Los módulos /stumpy y /nhits lo
consultan antes de mostrar nada: sin sensores dicen "Sin datos de sensores: la
detección requiere telemetría real" y no hay alertas de IA.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import telemetria_ia

router = APIRouter(prefix="/ia", tags=["IA"])


@router.get("/estado")
def estado_ia(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
):
    if not db.execute(text("SELECT 1 FROM municipios WHERE id = :id"), {"id": red_id}).first():
        raise HTTPException(status_code=404, detail="Red no encontrada")
    return telemetria_ia.estado_telemetria(db, red_id)
