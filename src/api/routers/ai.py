# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
AI status per network (F5).

`GET /api/v1/ai/status?network_id=` tells whether anomaly detection and the
forecast have enough real telemetry. The /stumpy and /nhits modules
query it before showing anything: without sensors they say "Sin datos de sensores: la
detección requiere telemetría real" and there are no AI alerts.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import ai_telemetry, networks

router = APIRouter(prefix="/ai", tags=["IA"])


@router.get("/status", summary="Estado Ia")
def ai_status(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
):
    if not networks.exists(db, network_id):
        raise HTTPException(status_code=404, detail="Red no encontrada")
    return ai_telemetry.telemetry_status(db, network_id)
