# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Analytics on measured telemetry (stage E1). E1a: demand forecast per flow sensor."""

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.analytics import ForecastRequested, ForecastRuns, NetworkForecast
from api.services.analytics import forecast

router = APIRouter(prefix="/analytics", tags=["Analítica"])


@router.get("/forecast", response_model=NetworkForecast, summary="Consultar Pronostico")
def get_forecast(
    network_id: int = Query(..., ge=1),
    node_id: str | None = Query(None, max_length=50, description="Un solo sensor de caudal"),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """
    Pronóstico vigente del caudal de las próximas 24 horas, con su error y si supera repetir la semana anterior.

    Un sensor sin 28 días seguidos de caudal medido no tiene pronóstico y dice el motivo.
    """
    return forecast.latest_forecast(db, network_id, [node_id] if node_id else None)


@router.get("/forecast/runs", response_model=ForecastRuns, summary="Listar Corridas Pronostico")
def list_forecast_runs(
    network_id: int = Query(..., ge=1),
    node_id: str | None = Query(None, max_length=50),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """Corridas del pronóstico, de la más reciente a la más antigua, con el error de cada modelo comparado."""
    return {"network_id": network_id, "runs": forecast.list_runs(db, network_id, node_id, limit=limit, offset=offset)}


@router.post("/forecast/execute", status_code=202, response_model=ForecastRequested, summary="Ejecutar Pronostico")
def execute_forecast(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """
    Encola el pronóstico de los sensores de caudal de la red.

    Responde 409 con el motivo si la función está apagada, si ya hay uno en curso o si ningún sensor tiene
    datos suficientes.
    """
    return {"task_id": forecast.request_run(db, network_id), "message": "Pronóstico encolado"}
