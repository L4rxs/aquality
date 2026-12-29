# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
KPI router. E1a: the demand forecast is read from the runs stored by `api.services.analytics.forecast`.

This route is older than ``/api/v1/analytics/forecast`` and keeps the shape of its response.
"""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import ai_telemetry
from api.services.analytics import forecast

router = APIRouter(prefix="/api/v1/kpis", tags=["KPIs"])


# F5: GET /kpis/summary was removed: it returned fixed example figures (pressure, NRW, alerts, chlorine) and nobody
# used it.


class HourForecast(BaseModel):
    hour: int = Field(..., description="Posición de la hora en el pronóstico, desde 0")
    demand_ls: float
    normalized_demand: float | None = Field(
        None, description="Entre el mínimo (0) y el máximo (1) del caudal medido; nulo si fue constante"
    )
    timestamp: datetime = Field(..., description="Inicio de la hora, con zona horaria")


class NodeForecast(BaseModel):
    node_id: str
    forecasts: list[HourForecast]
    model: str
    mae: float = Field(..., description="Error absoluto medio en la validación, en L/s")
    baseline_mae: float = Field(..., description="Error absoluto medio de repetir la semana anterior, en L/s")
    beats_baseline: bool
    message: str | None = None


class ForecastResponse(BaseModel):
    model_trained: bool
    trained_at: str | None = None
    nodes_requested: int
    nodes_found: int
    forecasts: list[NodeForecast]
    # F5: the forecast only uses real flow telemetry
    without_telemetry: bool = False
    message: str | None = None


def _node_forecast(sensor: dict[str, Any]) -> dict[str, Any]:
    run = sensor["run"]
    span = run["observed_max"] - run["observed_min"]
    hours = [
        {
            "hour": position,
            "demand_ls": h["demand_ls"],
            "normalized_demand": round((h["demand_ls"] - run["observed_min"]) / span, 6) if span > 0 else None,
            "timestamp": h["timestamp"],
        }
        for position, h in enumerate(sensor["hours"])
    ]
    return {**run, "node_id": sensor["node_id"], "forecasts": hours}


@router.get("/demand-forecast", response_model=ForecastResponse, summary="Predecir Demanda")
def forecast_demand(
    nodes: str = Query(..., description="Lista de nodos separados por coma, ej: J-105,J-110"),
    network_id: int | None = Query(None, description="Red de los sensores de caudal"),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Pronóstico de caudal (L/s) de las próximas 24 horas para los sensores pedidos.

    Se lee de la última corrida guardada. Si no hay pronóstico vigente, la lista llega vacía con el motivo.
    """
    node_list = [n.strip() for n in nodes.split(",") if n.strip()]
    found: list[dict[str, Any]] = []
    message: str | None = ai_telemetry.NO_SENSORS_FORECAST_MESSAGE
    if network_id is not None:
        result = forecast.latest_forecast(db, network_id, node_list)
        found = [s for s in result["sensors"] if s["hours"]]
        # The reason of the only sensor asked for says more than that of the network
        reasons = {s["message"] for s in result["sensors"]}
        message = None if found else reasons.pop() if len(reasons) == 1 else result["message"]
    runs = [s["run"] for s in found]
    return {
        "model_trained": bool(runs),
        "trained_at": max(r["created_at"] for r in runs).isoformat() if runs else None,
        "nodes_requested": len(node_list),
        "nodes_found": len(found),
        "forecasts": [_node_forecast(s) for s in found],
        "without_telemetry": not found and message not in (forecast.NOT_GENERATED_MESSAGE, forecast.EXPIRED_MESSAGE),
        "message": message,
    }
