# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Possible leaks in measured telemetry (E1b): minimum night flow and difference with the model, both with CUSUM.

**Minimum night flow** (``cusum_mnf``). For each flow sensor and night, the lowest hourly mean inside the window
of `MNF_VENTANA`, in Colombian time. A night with fewer hours than `MNF_HORAS_MIN` is stored without a value and
with the reason; no gap is filled.

**Difference with the model** (``cusum_residuo``). Measured and simulated values of the **same hour** at the same
node, averaged over the day, with the sign a leak gives: the pressure drops below the model and the flow of a
source rises above it. The model only keeps hourly flow for the sources, so the flow sensors of other nodes are
not compared. Only days with their 24 hours count, because the difference changes along the day, and only since
the model of the network last changed: a new model moves the difference without any leak.

Both go through `cusum.evaluate`, with `CUSUM_K` and each with its own limit: `CUSUM_H` the night flow and
`CUSUM_H_RESIDUO` the difference, which a single limit cannot serve. Every evaluation is stored in
`anomaly_detections`. While the sum is over the limit there is **one** open alert per sensor and type; when a
person attends it, the sum starts again the next day.

Only measured readings are used: never the ones seeded for tests (``samples = -1``).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.local_time import COLOMBIA_TZ
from api.core.stored_json import to_api
from api.services.analytics.cusum import BASELINE_DAYS, Evaluation, evaluate
from api.services.analytics.rules import (
    CUSUM_LIMIT,
    CUSUM_RESIDUAL_LIMIT,
    CusumRules,
    NightRules,
    RuleUnavailable,
    cusum_rules,
    night_rules,
)
from api.services.analytics.runs import enqueue_run, last_result, refuse_if_running
from api.services.hydraulic_network import require_network
from core.config import settings

logger = logging.getLogger(__name__)

TASK_NAME = "api.tasks.analytics_tasks.detect_network"
TASK_KIND = "leak_detection"

NIGHT_METHOD = "cusum_mnf"
RESIDUAL_METHOD = "cusum_residuo"
METHODS = (NIGHT_METHOD, RESIDUAL_METHOD)
ALERT_TYPE = {NIGHT_METHOD: "caudal_nocturno_alto", RESIDUAL_METHOD: "residuo_persistente"}
LIMIT_RULE = {NIGHT_METHOD: CUSUM_LIMIT, RESIDUAL_METHOD: CUSUM_RESIDUAL_LIMIT}
UNIT = {"caudal": "L/s", "presion": "mca"}

# Amounts of data, not thresholds: the baseline plus one year of evaluated days, and how old the last day can be
HISTORY_DAYS = BASELINE_DAYS + 365
MAX_AGE_DAYS = 7
DAY_HOURS = 24

DISABLED_MESSAGE = "La detección de posibles fugas está apagada en esta instalación"
RUNNING_MESSAGE = "Ya hay una detección en curso para esta red. Espere a que termine"
NO_SENSORS_MESSAGE = "Sin datos de sensores: la detección requiere telemetría real de caudal o presión"
NOT_RUN_MESSAGE = "Sin datos: todavía no se ha ejecutado la detección en esta red"
NO_HOURLY_MODEL = "Sin evaluar: el modelo solo guarda el caudal por hora en las fuentes, no en este punto"
SUGGESTED_ACTION = "Revise el sensor y recorra la zona; puede incluir el punto en un plan de visita"

# Measured readings of a network: full hours, without the ones seeded for tests nor values that are not numbers
_MEASURED = """
       network_id = :network
   AND mean_value IS NOT NULL AND mean_value <> 'NaN'
   AND COALESCE(samples, 1) >= 0
   AND window_start >= :since
   AND window_start < date_bin('1 hour', CAST(:now AS timestamptz), TIMESTAMPTZ '2000-01-01 00:00:00+00')
"""
_HOUR = "date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00')"


@dataclass(frozen=True)
class Series:
    """Daily values of a sensor for one method, or the reason why it has none."""

    node_id: str
    sensor_type: str
    points: list[tuple[date, float]]
    reason: str | None = None
    model_sha256: str | None = None


def _local_day(now: datetime) -> date:
    return now.astimezone(COLOMBIA_TZ).date()


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=COLOMBIA_TZ)


def _bounds(network_id: int, now: datetime) -> dict[str, Any]:
    since = _midnight(_local_day(now) - timedelta(days=HISTORY_DAYS))
    return {"network": network_id, "now": now, "since": since, "zone": COLOMBIA_TZ.key}


# ─── Minimum night flow ─────────────────────────────────────────────────────


def store_nights(db: Session, network_id: int, rules: NightRules, now: datetime) -> int:
    """
    Computes every finished night of the history and stores the ones that are new or changed; returns how many.

    The nights go from the first reading of each sensor to the last window that already ended. Repeating it does
    not duplicate them, and late readings correct their night.
    """
    last_night = (now.astimezone(COLOMBIA_TZ).replace(tzinfo=None) - timedelta(hours=rules.end_hour)).date()
    result = db.execute(
        text(f"""
        WITH sensors AS (
            SELECT node_id, MIN(window_start) AT TIME ZONE :zone AS first_reading
              FROM telemetry_averages WHERE {_MEASURED} AND sensor_type = 'caudal' GROUP BY node_id
        ), nights AS (
            -- The first night is the first whose window had not ended when the sensor started
            SELECT s.node_id, d::date AS night
              FROM sensors s, generate_series(
                  ((s.first_reading - make_interval(hours => :end_hour))::date + 1)::timestamp,
                  CAST(:last_night AS date)::timestamp, INTERVAL '1 day') d
        ), hourly AS (
            SELECT node_id, {_HOUR} AS hour, ROUND(AVG(mean_value), 4)::float8 AS value
              FROM telemetry_averages
             WHERE {_MEASURED} AND sensor_type = 'caudal'
               AND EXTRACT(HOUR FROM window_start AT TIME ZONE :zone) >= :start_hour
               AND EXTRACT(HOUR FROM window_start AT TIME ZONE :zone) < :end_hour
             GROUP BY node_id, hour
        ), found AS (
            SELECT n.node_id, n.night, COUNT(h.hour)::int AS hours,
                   (ARRAY_AGG(h.value ORDER BY h.value, h.hour))[1] AS lowest,
                   (ARRAY_AGG(h.hour ORDER BY h.value, h.hour))[1] AS lowest_at
              FROM nights n
              LEFT JOIN hourly h ON h.node_id = n.node_id AND (h.hour AT TIME ZONE :zone)::date = n.night
             GROUP BY n.node_id, n.night
        )
        INSERT INTO night_flows AS f (network_id, node_id, night, min_flow, min_flow_at, measured_hours,
                                      required_hours, window_start_hour, window_end_hour, reason)
        SELECT :network, node_id, night,
               CASE WHEN hours >= :min_hours THEN lowest END,
               CASE WHEN hours >= :min_hours THEN lowest_at END,
               hours, :min_hours, :start_hour, :end_hour,
               CASE WHEN hours < :min_hours THEN format(
                   'Sin datos: la noche tiene %s de las %s horas medidas que se necesitan',
                   hours, CAST(:min_hours AS int)) END
          FROM found
        ON CONFLICT (network_id, node_id, night) DO UPDATE SET
               min_flow = EXCLUDED.min_flow, min_flow_at = EXCLUDED.min_flow_at,
               measured_hours = EXCLUDED.measured_hours, required_hours = EXCLUDED.required_hours,
               window_start_hour = EXCLUDED.window_start_hour, window_end_hour = EXCLUDED.window_end_hour,
               reason = EXCLUDED.reason, computed_at = now()
         WHERE (f.min_flow, f.min_flow_at, f.measured_hours, f.required_hours, f.window_start_hour,
                f.window_end_hour)
               IS DISTINCT FROM (EXCLUDED.min_flow, EXCLUDED.min_flow_at, EXCLUDED.measured_hours,
                                 EXCLUDED.required_hours, EXCLUDED.window_start_hour, EXCLUDED.window_end_hour)
    """),
        {
            **_bounds(network_id, now),
            "last_night": last_night,
            "start_hour": rules.start_hour,
            "end_hour": rules.end_hour,
            "min_hours": rules.min_hours,
        },
    )
    return int(getattr(result, "rowcount", 0))


def _nights(db: Session, network_id: int, now: datetime, node_id: str | None = None) -> dict[str, list[Any]]:
    """Stored nights of the history per sensor, in order."""
    out: dict[str, list[Any]] = {}
    for row in db.execute(
        text("""
        SELECT node_id, night, min_flow, min_flow_at, measured_hours, required_hours, window_start_hour,
               window_end_hour, reason
          FROM night_flows
         WHERE network_id = :network AND night >= :since AND (CAST(:node AS text) IS NULL OR node_id = :node)
         ORDER BY node_id, night
    """),
        {"network": network_id, "since": _local_day(now) - timedelta(days=HISTORY_DAYS), "node": node_id},
    ):
        out.setdefault(row.node_id, []).append(row)
    return out


def _night_series(nights: dict[str, list[Any]], rules: NightRules) -> list[Series]:
    """Nights with a value, only those of the current window: after the rule changes, some may keep the old one."""
    window = (rules.start_hour, rules.end_hour)
    return [
        Series(
            node_id,
            "caudal",
            [
                (n.night, n.min_flow)
                for n in rows
                if n.min_flow is not None and (n.window_start_hour, n.window_end_hour) == window
            ],
        )
        for node_id, rows in nights.items()
    ]


# ─── Difference with the model ──────────────────────────────────────────────


def _residual_series(db: Session, network_id: int, now: datetime) -> list[Series]:
    """
    Mean daily difference of each sensor, with the sign a leak gives, only for days with their 24 hours paired.

    ``demand`` of a source is negative in the results when it delivers water.
    """
    rows = db.execute(
        text(f"""
        WITH hourly AS (
            SELECT node_id, sensor_type, {_HOUR} AS hour, AVG(mean_value) AS value
              FROM telemetry_averages
             WHERE {_MEASURED} AND sensor_type IN ('caudal', 'presion')
               AND window_start < :today
             GROUP BY node_id, sensor_type, hour
        ), paired AS (
            SELECT h.node_id, h.sensor_type, h.hour,
                   h.sensor_type = 'presion' OR n.type = 'reservoir' AS is_comparable,
                   CASE WHEN h.sensor_type = 'presion' THEN r.pressure - h.value
                        WHEN n.type = 'reservoir' THEN h.value + r.demand END AS residual,
                   COALESCE(s.parameters ->> 'modelo_sha256', '') AS model
              FROM hourly h
              JOIN nodes n ON n.network_id = :network AND n.id = h.node_id
              LEFT JOIN simulation_results r
                     ON r.network_id = :network AND r.node_id = h.node_id AND r.timestamp = h.hour
              LEFT JOIN simulations s ON s.id = r.simulation_id
        )
        SELECT node_id, sensor_type, (hour AT TIME ZONE :zone)::date AS day, BOOL_AND(is_comparable) AS is_comparable,
               COUNT(residual) AS hours, AVG(residual)::float8 AS value,
               COUNT(DISTINCT model) FILTER (WHERE residual IS NOT NULL) AS models,
               MAX(model) FILTER (WHERE residual IS NOT NULL) AS model
          FROM paired
         GROUP BY node_id, sensor_type, day
         ORDER BY node_id, sensor_type, day
    """),
        {**_bounds(network_id, now), "today": _midnight(_local_day(now))},
    )
    by_sensor: dict[tuple[str, str], list[Any]] = {}
    for row in rows:
        by_sensor.setdefault((row.node_id, row.sensor_type), []).append(row)

    out = []
    for (node_id, sensor_type), days in by_sensor.items():
        if not days[0].is_comparable:
            out.append(Series(node_id, sensor_type, [], NO_HOURLY_MODEL))
            continue
        paired = [d for d in days if d.hours]
        model = paired[-1].model if paired and paired[-1].models == 1 else None
        points: list[tuple[date, float]] = []
        for day in reversed(paired):  # back to the last day with another model, or with two
            if day.models != 1 or day.model != model:
                break
            if day.hours == DAY_HOURS:
                points.append((day.day, day.value))
        points.reverse()
        reason = None
        if len(points) <= BASELINE_DAYS:
            reason = (
                f"Sin datos suficientes: se necesitan más de {BASELINE_DAYS} días con las {DAY_HOURS} horas medidas "
                f"y simuladas con el mismo modelo, y hay {len(points)}"
            )
        out.append(Series(node_id, sensor_type, points, reason, model))
    return out


# ─── Evaluation ─────────────────────────────────────────────────────────────


def _attended(db: Session, network_id: int, now: datetime) -> dict[tuple[str, str, str], date]:
    """(node, type, kind of sensor) → local day on which its last alert was attended."""
    rows = db.execute(
        text("""
        SELECT node_id, type, detail ->> 'tipo_sensor' AS sensor_type,
               (LEAST(MAX(acknowledged_at), CAST(:now AS timestamptz)) AT TIME ZONE :zone)::date AS day
          FROM alerts
         WHERE network_id = :network AND origin = 'analitica' AND acknowledged_at IS NOT NULL
         GROUP BY 1, 2, 3
    """),
        {"network": network_id, "now": now, "zone": COLOMBIA_TZ.key},
    )
    return {(r.node_id, r.type, r.sensor_type): r.day for r in rows}


def _evaluate(series: Series, method: str, rules: CusumRules, attended: dict, today: date) -> Evaluation:
    if series.reason:
        return Evaluation(reason=series.reason)
    result = evaluate(
        series.points, rules.k, rules.h, attended.get((series.node_id, ALERT_TYPE[method], series.sensor_type))
    )
    if result.last_day and result.last_day < today - timedelta(days=MAX_AGE_DAYS):
        return Evaluation(reason=f"Sin datos recientes: el último día con dato es el {result.last_day:%d-%m-%Y}")
    return result


def _documents(series: Series, result: Evaluation, rules: CusumRules, night: NightRules | None) -> tuple[dict, dict]:
    """``parameters`` and ``evidence`` as they are stored, with the Spanish keys of the other JSON documents."""
    baseline = result.baseline
    if baseline is None or result.last_day is None or result.score is None:
        raise ValueError("Una serie sin evaluar no tiene evidencia")
    parameters: dict[str, Any] = {"k": rules.k, "h": rules.h, "reglas": rules.used + (night.used if night else [])}
    if night:
        parameters["ventana"] = {
            "hora_inicio": night.start_hour,
            "hora_fin": night.end_hour,
            "horas_min": night.min_hours,
        }
    over = result.first_day_over
    evidence = {
        "unidad": UNIT[series.sensor_type],
        "linea_base": {
            "mediana": round(baseline.median, 4),
            "sigma": round(baseline.sigma, 4),
            "dias": baseline.days,
            "desde": baseline.since.isoformat(),
            "hasta": baseline.until.isoformat(),
        },
        "evaluacion": {
            "desde": min(result.cusum).isoformat(),
            "hasta": result.last_day.isoformat(),
            "dias": len(result.cusum),
        },
        "ultimo_valor": result.last_value,
        "cusum": round(result.score, 4),
        "primera_fecha_sobre_limite": over.isoformat() if over else None,
        "modelo_sha256": series.model_sha256 or None,
    }
    return parameters, evidence


def _number(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def _description(series: Series, method: str, evidence: dict[str, Any], since: date) -> str:
    usual, last = _number(evidence["linea_base"]["mediana"]), _number(evidence["ultimo_valor"])
    unit = evidence["unidad"]
    if method == NIGHT_METHOD:
        return (
            f"Caudal nocturno alto en {series.node_id} desde el {since:%d-%m-%Y}: {last} {unit} la última noche y "
            f"{usual} {unit} en su línea base. Es una posible fuga: hay que verificarla en campo."
        )
    what = "del caudal medido sobre" if series.sensor_type == "caudal" else "de la presión medida por debajo de"
    model = "el del modelo" if series.sensor_type == "caudal" else "la del modelo"
    return (
        f"Posible fuga cerca de {series.node_id} desde el {since:%d-%m-%Y}: la diferencia diaria {what} {model} pasó "
        f"de {usual} a {last} {unit}. Hay que verificarla en campo."
    )


def _store(db: Session, network_id: int, series: Series, method: str, result: Evaluation, documents) -> bool:
    """Evaluation of the last day and, if the sum is over the limit, its alert. True if the alert is new."""
    parameters, evidence = documents
    common = {
        "network": network_id,
        "node": series.node_id,
        "score": result.score,
        "limit": parameters["h"],
        "method": method,
    }
    db.execute(
        text("""
        INSERT INTO anomaly_detections AS a (network_id, node_id, "timestamp", anomaly_score, is_anomaly, threshold,
                                             metric, method, parameters, evidence)
        VALUES (:network, :node, :day, :score, :is_anomaly, :limit, :metric, :method, CAST(:parameters AS jsonb),
                CAST(:evidence AS jsonb))
        ON CONFLICT (network_id, method, node_id, metric, "timestamp")
              WHERE method IN ('cusum_residuo', 'cusum_mnf')
        DO UPDATE SET anomaly_score = EXCLUDED.anomaly_score, is_anomaly = EXCLUDED.is_anomaly,
                      threshold = EXCLUDED.threshold, parameters = EXCLUDED.parameters, evidence = EXCLUDED.evidence
         WHERE (a.parameters, a.evidence) IS DISTINCT FROM (EXCLUDED.parameters, EXCLUDED.evidence)
    """),
        {
            **common,
            "day": _midnight(result.last_day) if result.last_day else None,
            "is_anomaly": result.first_day_over is not None,
            "metric": series.sensor_type,
            "parameters": json.dumps(parameters),
            "evidence": json.dumps(evidence),
        },
    )
    if result.first_day_over is None:
        return False
    detail = {"metodo": method, "tipo_sensor": series.sensor_type, "parametros": parameters, "evidencia": evidence}
    # The index leaves one open alert even if another run or a person writes at the same time
    return bool(
        db.execute(
            text("""
        INSERT INTO alerts (network_id, node_id, type, severity, threshold_used, current_value, description,
                            suggested_action, origin, detail)
        VALUES (:network, :node, :type, 'warning', :limit,
                -- A sum that does not fit in the column stays only in the evidence
                CASE WHEN CAST(:score AS float8) < 999999 THEN CAST(:score AS float8) END,
                :description, :action, 'analitica', CAST(:detail AS jsonb))
        ON CONFLICT (network_id, node_id, type, (detail ->> 'tipo_sensor'))
              WHERE origin = 'analitica' AND is_active AND acknowledged_at IS NULL
        DO NOTHING RETURNING id
    """),
            {
                **common,
                "type": ALERT_TYPE[method],
                "description": _description(series, method, evidence, result.first_day_over),
                "action": SUGGESTED_ACTION,
                "detail": json.dumps(detail),
            },
        ).first()
    )


def run_network(db: Session, network_id: int, now: datetime | None = None) -> dict[str, Any]:
    """
    Stores the nights of a network, evaluates its sensors with both methods and opens the alerts, in one
    transaction. Two runs of the same network go one after the other.
    """
    now = now or datetime.now(UTC)
    require_network(db, network_id)
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('night_flows'), :network)"), {"network": network_id})

    reasons: dict[str, str] = {}
    cusum: dict[str, CusumRules] = {}
    night = None
    try:
        night = night_rules(db)
        stored = store_nights(db, network_id, night, now)
    except RuleUnavailable as exc:
        reasons[NIGHT_METHOD], stored = str(exc), 0
    for method in METHODS:
        try:
            cusum[method] = cusum_rules(db, LIMIT_RULE[method])
        except RuleUnavailable as exc:
            reasons.setdefault(method, str(exc))

    attended, today = _attended(db, network_id, now), _local_day(now)
    evaluated = new_alerts = 0
    not_evaluated: list[dict[str, Any]] = []
    residuals = _residual_series(db, network_id, now)
    # Without its rule there are no nights to read, but the sensors exist and must say why
    flow_sensors = [Series(s.node_id, "caudal", []) for s in residuals if s.sensor_type == "caudal"]
    nights = _night_series(_nights(db, network_id, now), night) if night else flow_sensors
    for method, sensors in ((NIGHT_METHOD, nights), (RESIDUAL_METHOD, residuals)):
        for series in sensors:
            reason = reasons.get(method)
            if reason is None:
                result = _evaluate(series, method, cusum[method], attended, today)
                reason = result.reason
                if reason is None:
                    documents = _documents(series, result, cusum[method], night if method == NIGHT_METHOD else None)
                    new_alerts += _store(db, network_id, series, method, result, documents)
                    evaluated += 1
            if reason:
                sensor = {"node_id": series.node_id, "sensor_type": series.sensor_type, "method": method}
                not_evaluated.append({**sensor, "reason": reason})
    db.commit()

    message = None
    if not evaluated:
        message = next(iter(reasons.values()), None) or (
            "Sin datos suficientes para evaluar ningún sensor" if not_evaluated else NO_SENSORS_MESSAGE
        )
    logger.info(
        "[DETECCION] red=%s noches=%d evaluadas=%d sin_evaluar=%d alertas_nuevas=%d",
        network_id,
        stored,
        evaluated,
        len(not_evaluated),
        new_alerts,
    )
    return {
        "network_id": network_id,
        "stored_nights": stored,
        "evaluated": evaluated,
        "not_evaluated": not_evaluated,
        "new_alerts": new_alerts,
        "message": message,
    }


def request_run(db: Session, network_id: int) -> str:
    """Enqueues the detection of a network; 409 with the reason if it is off or already running."""
    require_network(db, network_id)
    if not settings.analytics_enabled:
        raise DomainError(409, DISABLED_MESSAGE)
    refuse_if_running(db, TASK_KIND, network_id, RUNNING_MESSAGE)
    return enqueue_run(db, TASK_NAME, TASK_KIND, network_id)


# ─── Reads ──────────────────────────────────────────────────────────────────


def night_flow(
    db: Session, network_id: int, node_id: str | None = None, *, days: int = 90, now: datetime | None = None
) -> dict[str, Any]:
    """
    Stored nights of each flow sensor, with the baseline and the accumulated sum under the current rules.

    A sensor that is not evaluated keeps its nights and says why.
    """
    require_network(db, network_id)
    now = now or datetime.now(UTC)
    cusum = night = reason = None
    try:
        cusum = cusum_rules(db, CUSUM_LIMIT)
    except RuleUnavailable as exc:
        reason = str(exc)
    try:
        night = night_rules(db)
    except RuleUnavailable as exc:
        reason = str(exc)
    attended, today = _attended(db, network_id, now), _local_day(now)
    first_day = today - timedelta(days=days - 1)
    stored = _nights(db, network_id, now, node_id)
    series_of = {s.node_id: s for s in _night_series(stored, night)} if night else {}
    sensors = []
    for sensor_id, nights in stored.items():
        result = Evaluation(reason=reason)
        if cusum is not None and night is not None:
            result = _evaluate(series_of[sensor_id], NIGHT_METHOD, cusum, attended, today)
        sensors.append(
            {
                "node_id": sensor_id,
                "baseline": result.baseline,
                "is_over_limit": result.first_day_over is not None if result.reason is None else None,
                "first_day_over_limit": result.first_day_over,
                "message": result.reason,
                "nights": [{**n._mapping, "cusum": result.cusum.get(n.night)} for n in nights if n.night >= first_day],
            }
        )
    message = None
    if not sensors:
        message = reason or (NOT_RUN_MESSAGE if settings.analytics_enabled else DISABLED_MESSAGE)
    return {
        "network_id": network_id,
        "analytics_enabled": settings.analytics_enabled,
        "unit": UNIT["caudal"],
        "cusum_k": cusum.k if cusum else None,
        "cusum_h": cusum.h if cusum else None,
        "message": message,
        "sensors": sensors,
    }


def list_detections(
    db: Session,
    network_id: int,
    *,
    method: str | None = None,
    node_id: str | None = None,
    is_anomaly: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Stored evaluations, most recent first, and the sensors the last run could not evaluate, with the reason."""
    require_network(db, network_id)
    rows = db.execute(
        text("""
        SELECT id, node_id, metric AS sensor_type, method, ("timestamp" AT TIME ZONE :zone)::date AS day,
               anomaly_score AS cusum, threshold AS cusum_h, is_anomaly, parameters, evidence, created_at,
               COUNT(*) OVER () AS total
          FROM anomaly_detections
         WHERE network_id = :network AND method = ANY(:methods)
           AND (CAST(:node AS text) IS NULL OR node_id = :node)
           AND (CAST(:is_anomaly AS boolean) IS NULL OR is_anomaly = :is_anomaly)
         ORDER BY "timestamp" DESC, id DESC
         LIMIT :limit OFFSET :offset
    """),
        {
            "zone": COLOMBIA_TZ.key,
            "network": network_id,
            "methods": [method] if method else list(METHODS),
            "node": node_id,
            "is_anomaly": is_anomaly,
            "limit": limit,
            "offset": offset,
        },
    ).mappings()
    detections = [{**row, "parameters": to_api(row["parameters"]), "evidence": to_api(row["evidence"])} for row in rows]
    finished_at, last = last_result(db, TASK_KIND, network_id)
    not_evaluated = [
        s
        for s in last.get("not_evaluated", [])
        if (method is None or s["method"] == method) and (node_id is None or s["node_id"] == node_id)
    ]
    message = last.get("message")
    if finished_at is None and not detections:
        message = NOT_RUN_MESSAGE if settings.analytics_enabled else DISABLED_MESSAGE
    return {
        "network_id": network_id,
        "analytics_enabled": settings.analytics_enabled,
        "total": detections[0]["total"] if detections else 0,
        "detections": detections,
        "last_run_at": finished_at,
        "not_evaluated": not_evaluated,
        "message": message,
    }
