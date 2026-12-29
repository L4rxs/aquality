# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sensor data for the AI (F5): the AI only runs on real telemetry.

N-HiTS and STUMPY used to train and detect on `simulation_results`, that is, on the
model's own output: they "predicted" and "detected" the model, not the network. Now the
only source is `telemetry_averages` ('valido' readings of `telemetry_raw` aggregated by
`telemetry_tasks`), turned into hourly series per sensor.

If a network does not have enough telemetry, the AI modules say so with
`NO_SENSORS_MESSAGE` and produce no alerts or forecasts.

Constants for the amount of data (they are not pressure thresholds):
- detection: `MIN_DETECTION_HOURS` hours with a pressure reading in the last
  `DETECTION_DAYS` days (48 h of pattern + 24 h to evaluate);
- forecast: the last `MIN_FORECAST_HOURS` hours (28 days) of measured flow **without a gap**, and the
  most recent one no older than `MAX_FORECAST_AGE_HOURS` (E1a). Gaps are not filled: a seasonal model
  needs the hours of the previous weeks, and an invented one would be a measurement nobody took.

The forecast does not count the readings seeded for tests (``samples = -1``, `scripts.seed_test_telemetry`).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text

NO_SENSORS_MESSAGE = "Sin datos de sensores: la detección requiere telemetría real"
NO_SENSORS_FORECAST_MESSAGE = "Sin datos de sensores: el pronóstico requiere telemetría real"

DETECTION_DAYS = 7
MIN_DETECTION_HOURS = 72
FORECAST_DAYS = 90
MIN_FORECAST_HOURS = 672
MAX_FORECAST_AGE_HOURS = 6

_SERIES_SQL = text("""
    SELECT node_id,
           date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hour,
           AVG(mean_value) AS value
      FROM telemetry_averages
     WHERE network_id = :network
       AND sensor_type = :type
       AND mean_value IS NOT NULL
       AND window_start > NOW() - make_interval(days => :days)
     GROUP BY node_id, hour
     ORDER BY node_id, hour
""")

_COUNT_SQL = text("""
    SELECT node_id,
           COUNT(DISTINCT date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00')) AS hours,
           MIN(window_start) AS since, MAX(window_end) AS until
      FROM telemetry_averages
     WHERE network_id = :network
       AND sensor_type = :type
       AND mean_value IS NOT NULL
       AND window_start > NOW() - make_interval(days => :days)
     GROUP BY node_id
""")

# Measured flow by full hours: without the hour in progress nor the test readings.
_FLOW_HOURS = """
    SELECT node_id,
           date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hour,
           AVG(mean_value) AS value
      FROM telemetry_averages
     WHERE network_id = :network
       AND sensor_type = 'caudal'
       AND mean_value IS NOT NULL
       AND COALESCE(samples, 1) >= 0
       AND window_start > NOW() - make_interval(days => :days)
       AND window_start < date_bin('1 hour', NOW(), TIMESTAMPTZ '2000-01-01 00:00:00+00')
     GROUP BY node_id, hour
"""

# Hours of the most recent stretch without gaps of each sensor: consecutive hours share `stretch`.
_FLOW_STRETCHES = f"""
    WITH hourly AS ({_FLOW_HOURS}),
         numbered AS (
             SELECT node_id, hour, value,
                    hour - make_interval(hours => (ROW_NUMBER() OVER (PARTITION BY node_id ORDER BY hour))::int)
                        AS stretch
               FROM hourly
         ),
         latest AS (
             SELECT DISTINCT ON (node_id) node_id, stretch FROM numbered ORDER BY node_id, hour DESC
         )
"""

_FLOW_COVERAGE_SQL = text(f"""{_FLOW_STRETCHES}
    SELECT n.node_id, COUNT(*) AS hours, MIN(n.hour) AS since, MAX(n.hour) + INTERVAL '1 hour' AS until
      FROM numbered n JOIN latest l USING (node_id, stretch)
     GROUP BY n.node_id
     ORDER BY n.node_id
""")

_FLOW_SERIES_SQL = text(f"""{_FLOW_STRETCHES}
    SELECT n.hour, n.value
      FROM numbered n JOIN latest l USING (node_id, stretch)
     WHERE n.node_id = :node
     ORDER BY n.hour
""")


def flow_coverage(db, network_id: int) -> list[dict[str, Any]]:
    """
    Whether each flow sensor has enough data for a forecast, with the reason in Spanish when it does not.

    ``hours`` counts only the most recent stretch without gaps.
    """
    out: list[dict[str, Any]] = []
    oldest = datetime.now(UTC) - timedelta(hours=MAX_FORECAST_AGE_HOURS)
    for r in db.execute(_FLOW_COVERAGE_SQL, {"network": network_id, "days": FORECAST_DAYS}).mappings():
        hours, reason = int(r["hours"]), None
        if r["until"] < oldest:
            reason = f"Sin datos recientes: la última hora de caudal medido tiene más de {MAX_FORECAST_AGE_HOURS} horas"
        elif hours < MIN_FORECAST_HOURS:
            reason = (
                f"Sin datos suficientes: el pronóstico necesita {MIN_FORECAST_HOURS} horas seguidas de caudal medido "
                f"y hay {hours}"
            )
        out.append({**r, "hours": hours, "reason": reason})
    return out


def flow_series(db, network_id: int, node_id: str) -> list[tuple[datetime, float]]:
    """Measured flow (L/s) per hour of a sensor: its most recent stretch without gaps."""
    params = {"network": network_id, "node": node_id, "days": FORECAST_DAYS}
    return [(r.hour, float(r.value)) for r in db.execute(_FLOW_SERIES_SQL, params)]


def forecast_message(coverage: list[dict[str, Any]]) -> str | None:
    """Why the network has no forecast, or None if at least one sensor can have it."""
    if not coverage:
        return NO_SENSORS_FORECAST_MESSAGE
    if any(c["reason"] is None for c in coverage):
        return None
    return str(max(coverage, key=lambda c: (c["until"], c["hours"]))["reason"])


def hourly_series(db, network_id: int, kind: str, day_count: int) -> dict[str, list[tuple[datetime, float]]]:
    """Hourly series (average of each hour's windows) per sensor."""
    out: dict[str, list[tuple[datetime, float]]] = {}
    for f in db.execute(_SERIES_SQL, {"network": network_id, "type": kind, "days": day_count}).mappings():
        out.setdefault(f["node_id"], []).append((f["hour"], float(f["value"])))
    return out


def _coverage(rows, fit_items: list[str], day_count: int, minimum: int) -> dict[str, Any]:
    return {
        "sensors": len(rows),
        "enough_sensors": len(fit_items),
        "enough_nodes": fit_items,
        "max_hours": max((int(f["hours"]) for f in rows), default=0),
        "required_hours": minimum,
        "window_days": day_count,
        "since": min((f["since"] for f in rows), default=None),
        "until": max((f["until"] for f in rows), default=None),
    }


def telemetry_status(db, network_id: int) -> dict[str, Any]:
    """
    Can the AI work on this network?

    `detection.is_available` requires at least one pressure sensor with `MIN_DETECTION_HOURS`
    hours in the last `DETECTION_DAYS` days; `forecast.is_available`, a flow sensor with
    `MIN_FORECAST_HOURS` hours in a row (`flow_coverage`).
    """
    params = {"network": network_id, "type": "presion", "days": DETECTION_DAYS}
    rows = db.execute(_COUNT_SQL, params).mappings().all()
    fit_items = sorted(f["node_id"] for f in rows if f["hours"] >= MIN_DETECTION_HOURS)
    pressure = _coverage(rows, fit_items, DETECTION_DAYS, MIN_DETECTION_HOURS)
    coverage = flow_coverage(db, network_id)
    fit_items = [c["node_id"] for c in coverage if c["reason"] is None]
    flow = _coverage(coverage, fit_items, FORECAST_DAYS, MIN_FORECAST_HOURS)

    def _iso(v: datetime | None):
        return v.isoformat() if v is not None else None

    for c in (pressure, flow):
        c["since"], c["until"] = _iso(c["since"]), _iso(c["until"])

    det = pressure["enough_sensors"] > 0
    pro = flow["enough_sensors"] > 0
    return {
        "network_id": network_id,
        "source": "telemetria_promedios",
        "detection": {
            "is_available": det,
            "message": None if det else NO_SENSORS_MESSAGE,
            "pressure": pressure,
        },
        "forecast": {
            "is_available": pro,
            "message": forecast_message(coverage),
            "flow": flow,
        },
    }
