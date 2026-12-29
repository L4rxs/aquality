# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality — artificial intelligence tasks (`ml` profile).

F5 (honest AI): N-HiTS and STUMPY work ONLY on real telemetry (`telemetry_averages`, see
`api.services.ai_telemetry`). They used to train and detect on `simulation_results`, that is, on
the model's own output. A network without enough telemetry produces no alerts or forecasts:
`NO_SENSORS_MESSAGE` is reported.

STUMPY no longer marks as anomalous whatever exceeds the 95th percentile of the same series (that
always gives "anomalies"): it compares the last 24 h with the pattern of the previous days
(`evaluate_discordance`). The classifier's pressure thresholds come from `audit_rules`
(RegulatoryService).
"""

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

# Libraries of the `ml` profile, separately: STUMPY does not need PyTorch.
try:
    import stumpy
except ImportError:
    stumpy = None
try:
    import joblib
    from neuralforecast import NeuralForecast
    from neuralforecast.models import NHITS
    from sklearn.preprocessing import MinMaxScaler
except ImportError:
    MinMaxScaler = None
    joblib = None
    NeuralForecast = None
    NHITS = None

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session
from api.services import ai_telemetry
from api.services.regulatory import RegulatoryService

logger = logging.getLogger(__name__)

# Constantes
MIN_RECORDS_PER_NODE = 336  # 14 days × 24 hours
DATASET_PATH = "/app/ia/datasets/dataset_global.parquet"
SCALER_PATH = "/app/ia/modelos/scaler_global.pkl"
AI_DIRECTORY = "/app/ia"

# STUMPY: 24 h window. A recent window is discordant if its nearest neighbour in the historical pattern is farther than
# DISCORDANCE_FACTOR times the largest distance seen WITHIN the history itself. These are dimensionless constants
# (z-normalized distances), not pressure thresholds.
WINDOW_HOURS = 24
DISCORDANCE_FACTOR = 1.5
# A drop of more than DROP_SIGMAS standard deviations of the pattern is labelled as a possible break (statistics of the
# series, not a value in mwc).
DROP_SIGMAS = 3.0


def _prepare_global_dataset() -> dict:
    """
    ETL: extracts data from the database, formats it for NeuralForecast, normalizes and stores it.

    Returns:
        dict with the trained nodes, the discarded ones and the total of records
    """
    logger.info("🔄 Iniciando ETL de datos para IA...")

    # 1. Extract hourly series of measured flow (F5: never simulation_results)
    with task_session() as db:
        networks = [r[0] for r in db.execute(text("SELECT id FROM networks WHERE is_active"))]
        rows: list[Any] = []
        for network_id in networks:
            for node_id, series in ai_telemetry.hourly_series(
                db, network_id, "caudal", ai_telemetry.FORECAST_DAYS
            ).items():
                rows.extend((f"{network_id}:{node_id}", ts, v) for ts, v in series if v >= 0)

    if not rows:
        raise ValueError(ai_telemetry.NO_SENSORS_FORECAST_MESSAGE)

    df_raw = pd.DataFrame(rows, columns=["node_id", "timestamp", "demand"])
    logger.info(f"   Datos crudos: {len(df_raw):,} registros, {df_raw['node_id'].nunique()} nodos")

    # 2. Convert the timestamp and drop the time zone (NeuralForecast requires it)
    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], utc=True)
    df_raw["ds"] = df_raw["timestamp"].dt.tz_localize(None)

    # 3. Filter nodes with enough data
    count_by_node = df_raw["node_id"].value_counts()
    valid_nodes = count_by_node[count_by_node >= MIN_RECORDS_PER_NODE].index.tolist()
    discarded_nodes = count_by_node[count_by_node < MIN_RECORDS_PER_NODE].index.tolist()

    df = df_raw[df_raw["node_id"].isin(valid_nodes)].copy()
    logger.info(f"   Nodos válidos (≥{MIN_RECORDS_PER_NODE} reg): {len(valid_nodes)}")
    logger.info(f"   Nodos descartados: {len(discarded_nodes)}")

    # 4. Rename columns to NeuralForecast's format
    df = df.rename(columns={"node_id": "unique_id", "demand": "y"})

    # 5. Ordenar correctamente (NeuralForecast requiere esto)
    df = df.sort_values(["unique_id", "ds"]).reset_index(drop=True)

    # 6. Fill small gaps with forward fill
    df["y"] = df.groupby("unique_id")["y"].ffill()
    df["y"] = df.groupby("unique_id")["y"].bfill()

    # Remove nodes that still have nulls after the fill
    df = df.dropna(subset=["y"])

    # 7. Normalize with MinMaxScaler PER NODE. This is CRITICAL so recalibrations do not destroy the model
    scalers = {}
    dfs_normalized = []

    for node_id, group in df.groupby("unique_id"):
        scaler = MinMaxScaler(feature_range=(0, 1))
        values = group["y"].values.reshape(-1, 1)
        normalized = scaler.fit_transform(values).flatten()

        scalers[node_id] = scaler
        normalized_group = group.copy()
        normalized_group["y"] = normalized
        dfs_normalized.append(normalized_group)

    df_final = pd.concat(dfs_normalized, ignore_index=True)

    # 8. Asegurar formato final correcto
    df_final = df_final[["unique_id", "ds", "y"]].copy()
    df_final["ds"] = pd.to_datetime(df_final["ds"])
    df_final["y"] = df_final["y"].astype(float)

    # 9. Guardar dataset
    os.makedirs(os.path.dirname(DATASET_PATH), exist_ok=True)
    df_final.to_parquet(DATASET_PATH, index=False)
    logger.info(f"   Dataset guardado: {DATASET_PATH}")
    logger.info(f"   Shape final: {df_final.shape}")

    # 10. Guardar scalers
    os.makedirs(os.path.dirname(SCALER_PATH), exist_ok=True)
    joblib.dump(scalers, SCALER_PATH)
    logger.info(f"   Scalers guardados: {SCALER_PATH}")

    return {
        "nodos_entrenados": len(valid_nodes),
        "nodos_descartados": len(discarded_nodes),
        "total_registros": len(df_final),
        "ruta_dataset": DATASET_PATH,
        "ruta_scaler": SCALER_PATH,
    }


@shared_task(name="api.tasks.ai_tasks.train_nhits")
def train_nhits() -> str:
    """
    Trains a global N-HiTS model with the measured flow of every network.
    Without enough telemetry it does not train (simulation_results is not used).
    Each sensor's series is identified as "network id:node id".

    E1a: it is no longer scheduled. The forecast of the platform is `api.tasks.analytics_tasks`; nothing
    reads this model, which is trained only if someone sends the task by hand with the `ml` profile.

    Returns:
        str with a summary of the training
    """
    logger.info("🧠 Iniciando entrenamiento N-HiTS global...")

    # 1. Prepare the dataset (ETL) — flow telemetry only (F5)
    try:
        info_etl = _prepare_global_dataset()
    except ValueError as exc:
        logger.info("N-HiTS no se entrena: %s", exc)
        return f"N-HiTS sin entrenar: {exc}"

    # 2. Cargar dataset
    df = pd.read_parquet(info_etl["ruta_dataset"])
    logger.info(f"   Dataset cargado: {df.shape}")

    # 3. Configurar modelo N-HiTS
    model = NHITS(
        h=24,
        input_size=48,
        max_steps=1000,
        learning_rate=1e-3,
        scaler_type="standard",
    )

    # 4. Wrap in NeuralForecast
    nf = NeuralForecast(
        models=[model],
        freq="H",
    )

    # 5. Train (a SINGLE fit for the WHOLE network)
    logger.info(f"   Entrenando {info_etl['nodos_entrenados']} nodos en paralelo...")
    nf.fit(df=df)
    logger.info("   ✅ Entrenamiento completado")

    # 6. Guardar modelo
    model_path = "/app/ia/modelos/global_nhits"
    import shutil

    if os.path.exists(model_path):
        shutil.rmtree(model_path)

    nf.save(model_path)
    logger.info(f"   Modelo guardado: {model_path}")

    # 7. Store the training metadata
    metadata = {
        "fecha_entrenamiento": datetime.now(UTC).isoformat(),
        "nodos_entrenados": info_etl["nodos_entrenados"],
        "nodos_descartados": info_etl["nodos_descartados"],
        "total_registros": info_etl["total_registros"],
        "h": 24,
        "input_size": 48,
        "max_steps": 1000,
        "ruta_dataset": info_etl["ruta_dataset"],
    }
    metadata_path = "/app/ia/modelos/global_nhits/metadatos.json"
    import json

    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)

    return (
        f"N-HiTS entrenado: {info_etl['nodos_entrenados']} nodos, "
        f"{info_etl['total_registros']:,} registros, "
        f"{info_etl['nodos_descartados']} descartados"
    )


def evaluate_discordance(series, m: int = WINDOW_HOURS) -> dict[str, Any] | None:
    """
    Do the last ``m`` hours leave the pattern of the previous days?

    - history = the series without its last ``m`` hours; its Matrix Profile (self-join) gives the
      reference: the largest distance between a window of the history and its most similar neighbour;
    - recent = the windows that end in the last ``m`` hours, joined against the history (AB-join).

    It is an anomaly only if the worst recent window exceeds ``DISCORDANCE_FACTOR`` times that
    reference. A series that repeats its pattern gives no anomaly (with the previous 95th percentile
    it always did). Returns None if there is no anomaly or not enough data
    (``ai_telemetry.MIN_DETECTION_HOURS``).
    """
    x = np.asarray(series, dtype=float)
    if len(x) < ai_telemetry.MIN_DETECTION_HOURS or len(x) < 3 * m:
        return None
    hist = x[:-m]
    recent = x[-(2 * m - 1) :]
    if np.isnan(hist).all() or np.isnan(recent).all():
        return None
    mp_hist = stumpy.stump(hist, m)[:, 0].astype(float)
    mp_hist = mp_hist[np.isfinite(mp_hist)]
    if mp_hist.size == 0:
        return None
    reference = float(mp_hist.max())
    mp_ab = stumpy.stump(recent, m, T_B=hist, ignore_trivial=False)[:, 0].astype(float)
    finite = np.where(np.isfinite(mp_ab), mp_ab, -np.inf)
    idx = int(np.argmax(finite))
    score = float(finite[idx])
    if not np.isfinite(score) or reference <= 0 or score <= DISCORDANCE_FACTOR * reference:
        return None
    valid = hist[np.isfinite(hist)]
    return {
        "puntaje": round(score, 4),
        "referencia": round(reference, 4),
        "factor": DISCORDANCE_FACTOR,
        # index (in the full series) of the most discordant recent window
        "inicio_ventana": len(x) - (2 * m - 1) + idx,
        "media_patron": float(valid.mean()) if valid.size else None,
        "desviacion_patron": float(valid.std()) if valid.size > 1 else None,
    }


def _classify_stumpy_anomaly(
    current_pressure: float,
    minimum: dict[str, Any],
    pattern_mean: float | None = None,
    pattern_deviation: float | None = None,
) -> dict:
    """
    Classifies a discordance of a pressure sensor.

    ``minimum`` is the network's minimum pressure from `audit_rules`
    (`RegulatoryService.min_pressure`): no value in mwc is fixed here.
    """
    if minimum.get("valor") is not None and current_pressure < minimum["valor"]:
        return {
            "tipo": "presion_baja",
            "severidad": "critical",
            "descripcion": (
                f"Presión medida {current_pressure:.1f} mca, por debajo del mínimo de "
                f"{minimum['valor']:g} mca ({minimum['regla']}, {minimum['nota']}). "
                "Patrón distinto al de los días anteriores."
            ),
            "accion_sugerida": "Verificar en campo. Enviar cuadrilla si persiste más de 1 hora.",
        }
    if (
        pattern_mean is not None
        and pattern_deviation
        and current_pressure - pattern_mean < -DROP_SIGMAS * pattern_deviation
    ):
        return {
            "tipo": "rotura_probable",
            "severidad": "warning",
            "descripcion": (
                f"Caída de {pattern_mean - current_pressure:.1f} mca frente al patrón del sensor "
                f"(más de {DROP_SIGMAS:g} desviaciones). Posible rotura o maniobra no registrada."
            ),
            "accion_sugerida": "Revisar la operación de válvulas cercanas y confirmar en campo.",
        }
    return {
        "tipo": "patron_atipico",
        "severidad": "warning",
        "descripcion": "Patrón de presión medido distinto al de los días anteriores (Matrix Profile).",
        "accion_sugerida": "Monitorear. Si persiste 3 horas o más, escalar al ingeniero.",
    }


def _detect_in_network(db, network_id: int) -> dict[str, Any]:
    """Detection on a network's pressure sensors. Without telemetry: nothing."""
    status = ai_telemetry.telemetry_status(db, network_id)["detection"]
    if not status["is_available"]:
        return {"red_id": network_id, "estado": "sin_datos", "mensaje": status["message"], "sensores": 0, "alertas": 0}
    fit_items = set(status["pressure"]["enough_nodes"])
    minimum = RegulatoryService(db).network_pressure_thresholds(network_id)["minima"]
    series = ai_telemetry.hourly_series(db, network_id, "presion", ai_telemetry.DETECTION_DAYS)
    alerts = 0
    for node_id, points in series.items():
        if node_id not in fit_items:
            continue
        idx = pd.DatetimeIndex([ts for ts, _ in points])
        hourly = pd.Series([v for _, v in points], index=idx)
        hourly = hourly.reindex(pd.date_range(idx.min(), idx.max(), freq="h"))
        res = evaluate_discordance(hourly.to_numpy())
        if not res:
            continue
        window = hourly.iloc[res["inicio_ventana"] : res["inicio_ventana"] + WINDOW_HOURS].dropna()
        if window.empty:
            continue
        current_pressure = float(window.min())
        info = _classify_stumpy_anomaly(current_pressure, minimum, res["media_patron"], res["desviacion_patron"])
        existing = db.execute(
            text("""
            SELECT id FROM alerts
             WHERE network_id = :network AND node_id = :node AND type = :type AND origin = 'ia_telemetria'
               AND acknowledged_at IS NULL AND created_at > NOW() - INTERVAL '1 hour'
        """),
            {"network": network_id, "node": node_id, "type": info["tipo"]},
        ).first()
        if existing:
            continue
        detail = {
            "evidencia": "telemetria",
            "sensor": node_id,
            "metodo": "matrix_profile",
            "puntaje": res["puntaje"],
            "referencia": res["referencia"],
            "factor": res["factor"],
            "ventana": {"inicio": window.index[0].isoformat(), "fin": window.index[-1].isoformat()},
            "regla_presion_minima": minimum,
        }
        db.execute(
            text("""
            INSERT INTO alerts (network_id, node_id, type, severity, threshold_used, current_value,
                                 description, suggested_action, origin, detail)
            VALUES (:network, :node, :type, :sev, :threshold, :value, :desc, :action, 'ia_telemetria',
                    CAST(:detail AS jsonb))
        """),
            {
                "network": network_id,
                "node": node_id,
                "type": info["tipo"],
                "sev": info["severidad"],
                "threshold": minimum.get("valor"),
                "value": current_pressure,
                "desc": info["descripcion"],
                "action": info["accion_sugerida"],
                "detail": json.dumps(detail, default=str),
            },
        )
        db.commit()
        alerts += 1
        logger.warning(
            "Anomalía [%s] en %s (red %s): puntaje=%.2f ref=%.2f",
            info["tipo"],
            node_id,
            network_id,
            res["puntaje"],
            res["referencia"],
        )
    return {"red_id": network_id, "estado": "evaluada", "sensores": len(fit_items), "alertas": alerts}


@shared_task(name="api.tasks.ai_tasks.detect_stumpy_anomalies")
def detect_stumpy_anomalies() -> dict[str, Any]:
    """
    Detects pressure anomalies with Matrix Profile (STUMPY) on real telemetry, network by
    network. A network without enough telemetry generates no alerts.
    """
    if stumpy is None:
        return {"estado": "sin_libreria", "mensaje": "STUMPY no está instalado (requiere el perfil ml)."}
    with task_session() as db:
        networks = [r[0] for r in db.execute(text("SELECT id FROM networks WHERE is_active ORDER BY id"))]
        results = [_detect_in_network(db, network_id) for network_id in networks]
    total = sum(r["alertas"] for r in results)
    logger.info("STUMPY: %d redes, %d alertas nuevas", len(results), total)
    return {"estado": "completado", "alertas": total, "redes": results}
