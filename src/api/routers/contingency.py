# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Contingency mode (E0m). Logic lives in ``api.services.contingency``."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.contingency import ContingencyElements, ContingencyQueued, ContingencyRequest
from api.services import contingency as svc

router = APIRouter(prefix="/contingency", tags=["Contingencias"])


@router.get("/elements", summary="Bombas, captaciones y tanques que pueden fallar")
def get_elements(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> ContingencyElements:
    """Elementos activos de la red. Las tuberías se piden en `/escenarios/cierre/tuberias`."""
    return ContingencyElements(**svc.list_elements(db, network_id))


@router.post("", status_code=202, summary="Analizar una contingencia (asíncrono)")
def analyze(
    data: ContingencyRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador"])),
) -> ContingencyQueued:
    """
    Simula la falla sobre una copia del modelo activo y devuelve, en la tarea, los
    sectores sin agua y desde qué hora, la reserva de cada tanque, el orden de
    restablecimiento propuesto y el borrador del aviso. No acciona equipos ni envía mensajes.
    """
    return ContingencyQueued(**svc.enqueue(db, data, current_user))
