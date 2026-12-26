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
- forecast: `MIN_FORECAST_HOURS` hours with a flow reading (14 days).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import text

NO_SENSORS_MESSAGE = "Sin datos de sensores: la detección requiere telemetría real"
NO_SENSORS_FORECAST_MESSAGE = "Sin datos de sensores: el pronóstico requiere telemetría real"

DETECTION_DAYS = 7
MIN_DETECTION_HOURS = 72
FORECAST_DAYS = 90
MIN_FORECAST_HOURS = 336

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


def hourly_series(db, network_id: int, kind: str, day_count: int) -> dict[str, list[tuple[datetime, float]]]:
    """Hourly series (average of each hour's windows) per sensor."""
    out: dict[str, list[tuple[datetime, float]]] = {}
    for f in db.execute(_SERIES_SQL, {"network": network_id, "type": kind, "days": day_count}).mappings():
        out.setdefault(f["node_id"], []).append((f["hour"], float(f["value"])))
    return out


def _coverage(db, network_id: int, kind: str, day_count: int, minimum: int) -> dict[str, Any]:
    rows = db.execute(_COUNT_SQL, {"network": network_id, "type": kind, "days": day_count}).mappings().all()
    fit_items = sorted(f["node_id"] for f in rows if f["hours"] >= minimum)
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

    `deteccion.disponible` requires at least one pressure sensor with `MIN_DETECTION_HOURS`
    hours in the last `DETECTION_DAYS` days; `pronostico.disponible`, a flow sensor with
    `MIN_FORECAST_HOURS`.
    """
    pressure = _coverage(db, network_id, "presion", DETECTION_DAYS, MIN_DETECTION_HOURS)
    flow = _coverage(db, network_id, "caudal", FORECAST_DAYS, MIN_FORECAST_HOURS)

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
            "message": None if pro else NO_SENSORS_FORECAST_MESSAGE,
            "flow": flow,
        },
    }
