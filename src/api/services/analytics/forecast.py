# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Demand forecast of the next 24 hours per flow sensor (E1a).

It replaces N-HiTS, which needed PyTorch and trained one model with the series of every network. Here each
sensor is fitted **alone**, with its own measured flow (`ai_telemetry.flow_series`) and inside the
organization context of its network, so no series of another sensor or organization can enter the fit.

**Candidates.** Repeating yesterday (``seasonal_naive_24``), repeating last week (``seasonal_naive_168``,
the baseline), ``mstl`` with daily and weekly seasonality, and ``gradient_boosting``: scikit-learn trees on
the flow of previous hours, the hour, the weekday and the Colombian holidays (computed by ``holidays``,
without Internet).

**Honesty.** Every candidate is measured on the last `VALIDATION_WINDOWS` days, each one forecast only with
the data before it. The one with the lowest mean absolute error is published if it beats the baseline; if
none does, the baseline is published and ``beats_baseline`` is false. The same windows choose the model and
measure it, so its error is somewhat optimistic: it compares models and does not promise an accuracy.

**Repeatable.** The seed is fixed and everything runs on one thread: the order in which several threads add
floating-point numbers changes the last decimals.

pandas and the forecasting libraries are imported inside the functions: the API only reads the tables.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.services import ai_telemetry
from api.services.analytics.runs import enqueue_run, refuse_if_running
from api.services.hydraulic_network import require_network
from core.config import settings

logger = logging.getLogger(__name__)

TASK_NAME = "api.tasks.analytics_tasks.forecast_network"
TASK_KIND = "forecast"

HORIZON_HOURS = 24
VALIDATION_WINDOWS = 7
RANDOM_SEED = 20260
BASELINE = "seasonal_naive_168"
# Hours, weekdays and holidays are those of the people who use the water
LOCAL_ZONE = ZoneInfo("America/Bogota")
LIBRARIES = ("statsforecast", "mlforecast", "utilsforecast", "scikit-learn", "holidays", "numpy", "pandas")

DISABLED_MESSAGE = "El pronóstico de demanda está apagado en esta instalación"
RUNNING_MESSAGE = "Ya hay un pronóstico en curso para esta red. Espere a que termine"
NOT_GENERATED_MESSAGE = "Sin datos: todavía no se ha generado un pronóstico para esta red"
EXPIRED_MESSAGE = "Sin datos: el último pronóstico ya venció y no se ha generado uno nuevo"
NO_BASELINE_IMPROVEMENT = "Ningún modelo supera repetir la semana anterior en la validación; se publica esa referencia"


# ─── Fit of one sensor (no database) ────────────────────────────────────────


def _holiday(dates):
    """1 on Colombian holidays (Ley 51 de 1983 included), computed by the library."""
    import holidays

    calendar = holidays.country_holidays("CO", years=range(dates.min().year, dates.max().year + 1))
    return [int(d in calendar) for d in dates.date]


def _statistical_models() -> dict[str, Any]:
    from statsforecast.models import MSTL, SeasonalNaive

    return {
        "seasonal_naive_24": SeasonalNaive(season_length=24, alias="seasonal_naive_24"),
        BASELINE: SeasonalNaive(season_length=168, alias=BASELINE),
        "mstl": MSTL(season_length=[24, 168], alias="mstl"),
    }


def _tree_forecaster():
    from mlforecast import MLForecast
    from mlforecast.lag_transforms import RollingMean
    from mlforecast.target_transforms import LocalStandardScaler
    from sklearn.ensemble import HistGradientBoostingRegressor

    # early_stopping would hold out random hours of the history
    trees = HistGradientBoostingRegressor(max_iter=150, early_stopping=False, random_state=RANDOM_SEED)
    return MLForecast(
        models={"gradient_boosting": trees},
        freq="h",
        lags=[1, 2, 24, 48, 168],
        lag_transforms={1: [RollingMean(24)]},
        date_features=["hour", "dayofweek"],
        target_transforms=[LocalStandardScaler()],
        num_threads=1,
    )


def _errors(validation, history, names: list[str]) -> dict[str, dict[str, float | None]]:
    """Errors of each candidate, averaged over the windows; None when it is not a number (flow in zero)."""
    import numpy as np
    from utilsforecast import losses

    def average(frame) -> dict[str, float]:
        return {n: float(frame[n].mean()) for n in names}

    tables = {
        "mae": average(losses.mae(validation, names)),
        "smape": average(losses.smape(validation, names)),
        "mase": average(losses.mase(validation, names, seasonality=168, train_df=history)),
    }
    total = float(validation["y"].abs().sum())
    tables["wape"] = {
        n: float((validation["y"] - validation[n]).abs().sum()) / total if total else float("nan") for n in names
    }
    return {
        n: {error: round(table[n], 6) if np.isfinite(table[n]) else None for error, table in tables.items()}
        for n in names
    }


def forecast_series(points: list[tuple[datetime, float]]) -> dict[str, Any]:
    """
    Validates the candidates on an hourly series without gaps and forecasts the next `HORIZON_HOURS`.

    Returns the published model, the errors of every candidate and ``hours``: (start of the hour in UTC, L/s).
    """
    import pandas as pd
    from statsforecast import StatsForecast
    from threadpoolctl import threadpool_limits

    if len(points) < ai_telemetry.MIN_FORECAST_HOURS:
        raise ValueError(f"El pronóstico necesita {ai_telemetry.MIN_FORECAST_HOURS} horas y hay {len(points)}")
    # The libraries work without a time zone: local time, which in Colombia has no changes during the year
    local = pd.DatetimeIndex([t for t, _ in points]).tz_convert(LOCAL_ZONE).tz_localize(None)
    history = pd.DataFrame({"unique_id": "sensor", "ds": local, "y": [v for _, v in points]})
    if not local.equals(pd.date_range(local[0], periods=len(local), freq="h")):
        raise ValueError("La serie del pronóstico tiene horas faltantes")
    history_with_holidays = history.assign(holiday=_holiday(local))
    future = pd.date_range(local[-1], periods=HORIZON_HOURS + 1, freq="h")[1:]

    models = _statistical_models()
    names = [*models, "gradient_boosting"]
    with threadpool_limits(1):
        cv: dict[str, Any] = {"h": HORIZON_HOURS, "step_size": HORIZON_HOURS, "n_windows": VALIDATION_WINDOWS}
        validation = StatsForecast(models=list(models.values()), freq="h", n_jobs=1).cross_validation(df=history, **cv)
        trees = _tree_forecaster().cross_validation(history_with_holidays, static_features=[], **cv)
        validation = validation.merge(
            trees.drop(columns="y"), on=["unique_id", "ds", "cutoff"], how="inner", validate="one_to_one"
        )
        if len(validation) != HORIZON_HOURS * VALIDATION_WINDOWS:
            raise RuntimeError("La validación del pronóstico quedó incompleta")
        # The flow of a sensor that never measured a return flow is not negative
        lowest = 0.0 if history["y"].min() >= 0 else None
        validation[names] = validation[names].clip(lower=lowest)
        metrics = _errors(validation, history, names)

        baseline_mae = metrics[BASELINE]["mae"]
        if baseline_mae is None:
            raise RuntimeError("La base del pronóstico no se pudo medir")
        valid = {n: m["mae"] for n, m in metrics.items() if m["mae"] is not None}
        best = min(valid, key=lambda n: valid[n])
        beats_baseline = valid[best] < baseline_mae
        model = best if beats_baseline else BASELINE

        if model == "gradient_boosting":
            forecaster = _tree_forecaster().fit(history_with_holidays, static_features=[])
            days = pd.DataFrame({"unique_id": "sensor", "ds": future, "holiday": _holiday(future)})
            forecast = forecaster.predict(HORIZON_HOURS, X_df=days)
        else:
            forecast = StatsForecast(models=[models[model]], freq="h", n_jobs=1).forecast(df=history, h=HORIZON_HOURS)
    values = forecast[model].clip(lower=lowest)
    if len(values) != HORIZON_HOURS or not values.map(pd.notna).all():
        raise RuntimeError(f"El modelo {model} no dio las {HORIZON_HOURS} horas del pronóstico")
    start = points[-1][0].astimezone(UTC) + timedelta(hours=1)
    return {
        "model": model,
        "mae": valid[model],
        "baseline_mae": baseline_mae,
        "beats_baseline": beats_baseline,
        "metrics": metrics,
        "observed_min": float(history["y"].min()),
        "observed_max": float(history["y"].max()),
        "hours": [(start + timedelta(hours=i), float(v)) for i, v in enumerate(values)],
    }


# ─── Runs of a network ──────────────────────────────────────────────────────


def library_versions() -> dict[str, str]:
    from importlib.metadata import version

    return {name: version(name) for name in LIBRARIES}


def _save(db: Session, network_id: int, node_id: str, task_id: str, points, result: dict[str, Any]) -> None:
    """One run and its hours, in one transaction."""
    run_id = db.execute(
        text("""
        INSERT INTO forecast_runs (network_id, node_id, data_source, model, baseline_model, horizon_hours,
                                   validation_windows, mae, baseline_mae, beats_baseline, metrics,
                                   observation_count, observed_min, observed_max, data_from, data_until,
                                   random_seed, versions, task_id)
        VALUES (:network, :node, 'telemetria', :model, :baseline, :horizon, :windows, :mae, :baseline_mae, :beats,
                CAST(:metrics AS jsonb), :count, :observed_min, :observed_max, :since, :until, :seed,
                CAST(:versions AS jsonb), :task)
        RETURNING id
    """),
        {
            "network": network_id,
            "node": node_id,
            "model": result["model"],
            "baseline": BASELINE,
            "horizon": HORIZON_HOURS,
            "windows": VALIDATION_WINDOWS,
            "mae": result["mae"],
            "baseline_mae": result["baseline_mae"],
            "beats": result["beats_baseline"],
            "metrics": json.dumps(result["metrics"], allow_nan=False),
            "count": len(points),
            "observed_min": result["observed_min"],
            "observed_max": result["observed_max"],
            "since": points[0][0],
            "until": points[-1][0] + timedelta(hours=1),
            "seed": RANDOM_SEED,
            "versions": json.dumps(library_versions()),
            "task": task_id,
        },
    ).scalar_one()
    db.execute(
        text("""
        INSERT INTO demand_forecasts (network_id, node_id, "timestamp", forecast_demand, horizon_hours, model, run_id)
        VALUES (:network, :node, :hour, :demand, :step, :model, :run)
    """),
        [
            {
                "network": network_id,
                "node": node_id,
                "hour": hour,
                "demand": demand,
                "step": step,
                "model": result["model"],
                "run": run_id,
            }
            for step, (hour, demand) in enumerate(result["hours"], 1)
        ],
    )
    db.commit()


def run_network(db: Session, network_id: int, task_id: str) -> dict[str, Any]:
    """
    Forecasts every flow sensor of the network that has enough data, and says why for the others.

    Each sensor is saved when it finishes: if the time runs out or the worker dies, what is done stays and a
    redelivery of the same task goes on with the rest. The sensors without a recent run go first.
    """
    require_network(db, network_id)
    coverage = ai_telemetry.flow_coverage(db, network_id)
    without_forecast = [{"node_id": c["node_id"], "reason": c["reason"]} for c in coverage if c["reason"]]
    previous = {
        r.node_id: r
        for r in db.execute(
            text("""
        SELECT node_id, MAX(created_at) AS last_run, BOOL_OR(task_id = :task) AS is_done
          FROM forecast_runs WHERE network_id = :network GROUP BY node_id
    """),
            {"network": network_id, "task": task_id},
        )
    }
    pending = [c["node_id"] for c in coverage if not c["reason"]]
    pending.sort(key=lambda n: (previous[n].last_run.timestamp() if n in previous else 0.0, n))
    saved, failed = 0, 0
    for node_id in pending:
        if node_id in previous and previous[node_id].is_done:
            saved += 1
            continue
        points = ai_telemetry.flow_series(db, network_id, node_id)
        db.rollback()  # no transaction stays open while the models are fitted
        try:
            result = forecast_series(points)
        except ValueError, RuntimeError, ArithmeticError:
            logger.exception("[PRONOSTICO] red=%s sensor=%s: el ajuste falló", network_id, node_id)
            failed += 1
            without_forecast.append({"node_id": node_id, "reason": "Sin datos: el ajuste del pronóstico falló"})
            continue
        _save(db, network_id, node_id, task_id, points, result)
        saved += 1
    if failed and not saved:
        raise RuntimeError(f"El pronóstico falló en los {failed} sensores de la red {network_id}")
    message = None if saved else ai_telemetry.forecast_message(coverage)
    logger.info("[PRONOSTICO] red=%s pronosticados=%d sin_pronostico=%d", network_id, saved, len(without_forecast))
    return {
        "network_id": network_id,
        "forecast_sensors": saved,
        "without_forecast": without_forecast,
        "message": message,
    }


def request_run(db: Session, network_id: int) -> str:
    """Enqueues the forecast of a network; 409 with the reason if it is off, running or without enough data."""
    require_network(db, network_id)
    if not settings.analytics_enabled:
        raise DomainError(409, DISABLED_MESSAGE)
    refuse_if_running(db, TASK_KIND, network_id, RUNNING_MESSAGE)
    message = ai_telemetry.forecast_message(ai_telemetry.flow_coverage(db, network_id))
    if message:
        raise DomainError(409, message)
    return enqueue_run(db, TASK_NAME, TASK_KIND, network_id)


# ─── Reads ──────────────────────────────────────────────────────────────────

_RUN_COLUMNS = """
    r.id, r.node_id, r.data_source, r.model, r.baseline_model, r.horizon_hours, r.validation_windows, r.mae,
    r.baseline_mae, r.beats_baseline, r.metrics, r.observation_count, r.observed_min, r.observed_max, r.data_from,
    r.data_until, r.random_seed, r.versions, r.created_at
"""


def _run(row) -> dict[str, Any]:
    run = dict(row)
    run["message"] = None if run["beats_baseline"] else NO_BASELINE_IMPROVEMENT
    return run


def list_runs(
    db: Session, network_id: int, node_id: str | None = None, *, limit: int = 50, offset: int = 0
) -> list[dict[str, Any]]:
    """Runs of the network, most recent first."""
    require_network(db, network_id)
    rows = db.execute(
        text(f"""
        SELECT {_RUN_COLUMNS}
          FROM forecast_runs r
         WHERE r.network_id = :network AND (CAST(:node AS text) IS NULL OR r.node_id = :node)
         ORDER BY r.created_at DESC, r.id DESC
         LIMIT :limit OFFSET :offset
    """),
        {"network": network_id, "node": node_id, "limit": limit, "offset": offset},
    ).mappings()
    return [_run(r) for r in rows]


def latest_run(db: Session, network_id: int, node_id: str) -> dict[str, Any] | None:
    """Most recent forecast run for one flow sensor (read contract for E2); None if none exists."""
    require_network(db, network_id)
    row = (
        db.execute(
            text(f"""
        SELECT {_RUN_COLUMNS}
          FROM forecast_runs r
         WHERE r.network_id = :network AND r.node_id = :node
         ORDER BY r.created_at DESC, r.id DESC
         LIMIT 1
    """),
            {"network": network_id, "node": node_id},
        )
        .mappings()
        .first()
    )
    return _run(row) if row is not None else None


def latest_forecast(db: Session, network_id: int, node_ids: list[str] | None = None) -> dict[str, Any]:
    """
    Last forecast of each flow sensor that is still valid: only its hours that have not ended.

    A sensor without one says why. ``message`` is the reason for the whole network when no sensor has any.
    """
    require_network(db, network_id)
    coverage = {c["node_id"]: c for c in ai_telemetry.flow_coverage(db, network_id)}
    runs = {
        r["node_id"]: _run(r)
        for r in db.execute(
            text(f"""
        SELECT DISTINCT ON (r.node_id) {_RUN_COLUMNS}
          FROM forecast_runs r
         WHERE r.network_id = :network AND (CAST(:nodes AS text[]) IS NULL OR r.node_id = ANY(:nodes))
         ORDER BY r.node_id, r.created_at DESC, r.id DESC
    """),
            {"network": network_id, "nodes": node_ids},
        ).mappings()
    }
    hours: dict[int, list[dict[str, Any]]] = {}
    for f in db.execute(
        text("""
        SELECT run_id, "timestamp", forecast_demand
          FROM demand_forecasts
         WHERE run_id = ANY(:runs) AND "timestamp" > NOW() - INTERVAL '1 hour'
         ORDER BY run_id, "timestamp"
    """),
        {"runs": [r["id"] for r in runs.values()]},
    ):
        hours.setdefault(f.run_id, []).append({"timestamp": f.timestamp, "demand_ls": float(f.forecast_demand)})

    requested = sorted(coverage.keys() | runs.keys()) if node_ids is None else list(dict.fromkeys(node_ids))
    sensors: list[dict[str, Any]] = []
    for node_id in requested:
        run = runs.get(node_id)
        valid = hours.get(run["id"], []) if run else []
        if valid:
            message = run["message"] if run else None
        elif node_id not in coverage:
            message = ai_telemetry.NO_SENSORS_FORECAST_MESSAGE
        else:
            message = coverage[node_id]["reason"] or (EXPIRED_MESSAGE if run else NOT_GENERATED_MESSAGE)
        sensors.append({"node_id": node_id, "run": run if valid else None, "hours": valid, "message": message})

    is_available = any(s["hours"] for s in sensors)
    message = None
    if not is_available:
        message = ai_telemetry.forecast_message(list(coverage.values()))
        if message is None:
            message = EXPIRED_MESSAGE if runs else NOT_GENERATED_MESSAGE
    return {
        "network_id": network_id,
        "is_available": is_available,
        "analytics_enabled": settings.analytics_enabled,
        "message": message,
        "sensors": sensors,
    }
