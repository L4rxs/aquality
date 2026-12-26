# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
KPI and AI router.
Phase 5: demand forecast with N-HiTS
"""

import logging
import os

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.core.database import get_db
from api.core.security import require_role
from api.services import ai_telemetry

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/kpis", tags=["KPIs"])

# Model paths
MODEL_PATH = "/app/ia/modelos/global_nhits"
SCALER_PATH = "/app/ia/modelos/scaler_global.pkl"


# F5: GET /kpis/resumen was removed: it returned fixed example figures (pressure, NRW, alerts, chlorine) and nobody
# used it.


class HourForecast(BaseModel):
    hora: int
    demanda_ls: float
    demanda_normalizada: float


class NodeForecast(BaseModel):
    nodo_id: str
    predicciones: list[HourForecast]


class ForecastResponse(BaseModel):
    modelo_entrenado: bool
    fecha_entrenamiento: str | None = None
    nodos_solicitados: int
    nodos_encontrados: int
    predicciones: list[NodeForecast]
    # F5: the forecast only uses real flow telemetry
    sin_telemetria: bool = False
    mensaje: str | None = None


@router.get("/prediccion_demanda", response_model=ForecastResponse, summary="Predecir Demanda")
async def forecast_demand(
    nodos: str = Query(..., description="Lista de nodos separados por coma, ej: J-105,J-110"),
    red_id: int | None = Query(None, description="Red de los sensores de caudal"),
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Predicción de demanda para los próximos 24 horas usando N-HiTS.

    Retorna las predicciones des-normalizadas (L/s reales) para cada nodo solicitado.
    """
    node_list = [n.strip() for n in nodos.split(",") if n.strip()]

    # F5: without enough flow telemetry there is no forecast (it used to "forecast" the demand simulated by the model
    # itself).
    status = ai_telemetry.telemetry_status(db, red_id)["pronostico"] if red_id is not None else None
    if status is None or not status["disponible"]:
        return ForecastResponse(
            modelo_entrenado=os.path.exists(MODEL_PATH),
            nodos_solicitados=len(node_list),
            nodos_encontrados=0,
            predicciones=[],
            sin_telemetria=True,
            mensaje=(status or {}).get("mensaje") or ai_telemetry.NO_SENSORS_FORECAST_MESSAGE,
        )

    # 1. Check that the model exists
    if not os.path.exists(MODEL_PATH):
        return ForecastResponse(
            modelo_entrenado=False,
            nodos_solicitados=len(node_list),
            nodos_encontrados=0,
            predicciones=[],
        )

    # 2. Cargar scaler
    if not os.path.exists(SCALER_PATH):
        raise HTTPException(status_code=500, detail="Scaler no encontrado. Ejecutar entrenamiento primero.")

    # The `api` image does not carry the AI libraries (they are in the worker of the `ml` profile, F1). Without them
    # the forecast cannot be served: it says so.
    try:
        import joblib
        from neuralforecast import NeuralForecast
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="La predicción N-HiTS no está instalada en este despliegue (requiere el perfil ml).",
        ) from exc

    scalers = joblib.load(SCALER_PATH)

    # 3. Last 48 hours of MEASURED flow of the requested sensors. The series of each sensor is identified as
    #    "red_id:node_id", as in training (api.tasks.ai_tasks).
    assert red_id is not None  # without a network there is no status and it already answered above
    series = ai_telemetry.hourly_series(db, red_id, "caudal", 2)
    rows = [(f"{red_id}:{n}", ts, v) for n in node_list for ts, v in series.get(n, [])]

    if not rows:
        raise HTTPException(status_code=404, detail=f"No hay caudal medido en las últimas 48 h para los nodos: {nodos}")

    df_recent = pd.DataFrame(rows, columns=["unique_id", "ds", "y"])
    df_recent["ds"] = pd.to_datetime(df_recent["ds"], utc=True).dt.tz_localize(None)

    # 4. Normalize the recent data with the SAME scaler
    dfs_norm = []
    for node_id, group in df_recent.groupby("unique_id"):
        scaler = scalers.get(node_id)
        if scaler is None:
            continue
        normalized_values = scaler.transform(group["y"].values.reshape(-1, 1)).flatten()
        normalized_group = group.copy()
        normalized_group["y"] = normalized_values
        dfs_norm.append(normalized_group)

    if not dfs_norm:
        raise HTTPException(status_code=404, detail="Ningún nodo solicitado tiene scaler entrenado.")

    df_input = pd.concat(dfs_norm, ignore_index=True)

    # 5. Load the model and predict
    nf = NeuralForecast.load(MODEL_PATH)

    forecast_df = nf.predict(df=df_input)

    # 6. De-normalize the predictions and format the response
    response_forecasts = []
    found_nodes = set()

    for node_id in node_list:
        key = f"{red_id}:{node_id}"
        scaler = scalers.get(key)
        if scaler is None:
            continue

        # Keep the predictions of this sensor
        node_preds = forecast_df[forecast_df["unique_id"] == key]
        if node_preds.empty:
            continue

        found_nodes.add(node_id)

        forecast_hours: list[HourForecast] = []
        for idx, row in node_preds.iterrows():
            # NeuralForecast sometimes outputs model names as column names, like 'NHITS'
            col_name = "NHITS" if "NHITS" in row else "NHiTS"
            if row.get(col_name) is None:
                continue  # no value from the model: it is not filled with 0
            normalized_value = float(row[col_name])
            # Des-normalizar
            actual_value = float(scaler.inverse_transform([[normalized_value]])[0][0])

            # Time of the prediction
            hour = int(idx % 24) if hasattr(idx, "__mod__") else len(forecast_hours)

            forecast_hours.append(
                HourForecast(
                    hora=hour,
                    demanda_ls=round(max(0, actual_value), 4),
                    demanda_normalizada=round(normalized_value, 6),
                )
            )

        response_forecasts.append(
            NodeForecast(
                nodo_id=node_id,
                predicciones=forecast_hours,
            )
        )

    # 7. Training date
    trained_on = None
    meta_path = os.path.join(MODEL_PATH, "metadatos.json")
    if os.path.exists(meta_path):
        import json

        with open(meta_path) as f:
            meta = json.load(f)
            trained_on = meta.get("fecha_entrenamiento")

    return ForecastResponse(
        modelo_entrenado=True,
        fecha_entrenamiento=trained_on,
        nodos_solicitados=len(node_list),
        nodos_encontrados=len(found_nodes),
        predicciones=response_forecasts,
    )
