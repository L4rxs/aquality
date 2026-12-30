# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Analytics on measured telemetry (stage E1). E1a: demand forecast. E1b: possible leaks."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.schemas.analytics import (
    MAX_INTEGER,
    Detections,
    ForecastRequested,
    ForecastRuns,
    IpufBalance,
    IpufBalanceCreate,
    IpufBalances,
    NetworkForecast,
    NetworkNightFlow,
)
from api.services.analytics import detection, forecast, ipuf_balance
from core.config import settings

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


@router.get("/night-flow", response_model=NetworkNightFlow, summary="Consultar Caudal Nocturno")
def get_night_flow(
    network_id: int = Query(..., ge=1),
    node_id: str | None = Query(None, max_length=50, description="Un solo sensor de caudal"),
    days: int = Query(90, ge=1, le=detection.HISTORY_DAYS, description="Noches hacia atrás"),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """
    Caudal mínimo de cada noche por sensor, en hora de Colombia, con su línea base y su suma acumulada.

    Una noche con pocas horas medidas no tiene valor y dice el motivo. Un valor alto es una posible fuga que hay
    que verificar en campo.
    """
    return detection.night_flow(db, network_id, node_id, days=days)


@router.get("/detections", response_model=Detections, summary="Listar Detecciones")
def list_detections(
    network_id: int = Query(..., ge=1),
    method: Literal["cusum_mnf", "cusum_residuo"] | None = Query(
        None, description="cusum_mnf (caudal nocturno) o cusum_residuo (medido y modelo)"
    ),
    node_id: str | None = Query(None, max_length=50),
    is_anomaly: bool | None = Query(None, description="True = solo las que superan el límite"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """
    Evaluaciones de posibles fugas, de la más reciente a la más antigua, con las reglas y la evidencia de cada una.

    También dice qué sensores no pudo evaluar la última detección y por qué.
    """
    return detection.list_detections(
        db, network_id, method=method, node_id=node_id, is_anomaly=is_anomaly, limit=limit, offset=offset
    )


@router.post("/ipuf-balance", status_code=201, response_model=IpufBalance, summary="Registrar Balance Ipuf")
def create_ipuf_balance(
    body: IpufBalanceCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """
    Registra agregados de un periodo para el balance IPUF (sin filas por suscriptor ni datos personales).

    Mientras no se confirme la fórmula oficial, se guarda `ipuf` vacío y `formula_version` vacía.
    Para corregir un registro sin borrarlo, indique `replaces_id`.
    """
    return ipuf_balance.record(db, body, int(current_user["id"]))


@router.get("/ipuf-balance", response_model=IpufBalances, summary="Consultar Balance Ipuf")
def get_ipuf_balance(
    network_id: int = Query(..., ge=1, le=MAX_INTEGER),
    period_start: date | None = Query(None, description="Filtra periodos que terminen desde esta fecha"),
    period_end: date | None = Query(None, description="Filtra periodos que empiecen hasta esta fecha"),
    sector_id: int | None = Query(None, ge=1, le=MAX_INTEGER),
    include_replaced: bool = Query(False, description="Incluir registros reemplazados por una corrección"),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Lee los balances IPUF agregados guardados para la red.

    No recalcula ni inventa cifras: mientras la fórmula oficial esté pendiente de confirmar, devuelve `ipuf` nulo.
    """
    rows = ipuf_balance.query(
        db,
        network_id,
        period_start=period_start,
        period_end=period_end,
        sector_id=sector_id,
        include_replaced=include_replaced,
    )
    return {
        "network_id": network_id,
        "analytics_enabled": settings.analytics_enabled,
        "formula_available": False,
        "message": ipuf_balance.PENDING_FORMULA_MESSAGE,
        "balances": rows,
    }
