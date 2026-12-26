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
    SELECT node_id AS nodo_id,
           date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hora,
           AVG(mean_value) AS valor
      FROM telemetry_averages
     WHERE network_id = :red
       AND sensor_type = :tipo
       AND mean_value IS NOT NULL
       AND window_start > NOW() - make_interval(days => :dias)
     GROUP BY node_id, hora
     ORDER BY node_id, hora
""")

_COUNT_SQL = text("""
    SELECT node_id AS nodo_id,
           COUNT(DISTINCT date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00')) AS horas,
           MIN(window_start) AS desde, MAX(window_end) AS hasta
      FROM telemetry_averages
     WHERE network_id = :red
       AND sensor_type = :tipo
       AND mean_value IS NOT NULL
       AND window_start > NOW() - make_interval(days => :dias)
     GROUP BY node_id
""")


def hourly_series(db, network_id: int, kind: str, day_count: int) -> dict[str, list[tuple[datetime, float]]]:
    """Hourly series (average of each hour's windows) per sensor."""
    out: dict[str, list[tuple[datetime, float]]] = {}
    for f in db.execute(_SERIES_SQL, {"red": network_id, "tipo": kind, "dias": day_count}).mappings():
        out.setdefault(f["nodo_id"], []).append((f["hora"], float(f["valor"])))
    return out


def _coverage(db, network_id: int, kind: str, day_count: int, minimum: int) -> dict[str, Any]:
    rows = db.execute(_COUNT_SQL, {"red": network_id, "tipo": kind, "dias": day_count}).mappings().all()
    fit_items = sorted(f["nodo_id"] for f in rows if f["horas"] >= minimum)
    return {
        "sensores": len(rows),
        "sensores_suficientes": len(fit_items),
        "nodos_suficientes": fit_items,
        "horas_max": max((int(f["horas"]) for f in rows), default=0),
        "horas_requeridas": minimum,
        "ventana_dias": day_count,
        "desde": min((f["desde"] for f in rows), default=None),
        "hasta": max((f["hasta"] for f in rows), default=None),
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
        c["desde"], c["hasta"] = _iso(c["desde"]), _iso(c["hasta"])

    det = pressure["sensores_suficientes"] > 0
    pro = flow["sensores_suficientes"] > 0
    return {
        "red_id": network_id,
        "fuente": "telemetria_promedios",
        "deteccion": {
            "disponible": det,
            "mensaje": None if det else NO_SENSORS_MESSAGE,
            "presion": pressure,
        },
        "pronostico": {
            "disponible": pro,
            "mensaje": None if pro else NO_SENSORS_FORECAST_MESSAGE,
            "caudal": flow,
        },
    }
