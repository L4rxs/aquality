# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Summary of a network's sensors for the telemetry module (F24b).

One card per sensor (node + type of measurement) with its latest value, the hourly series of
the last 24 h, the trend and the status against the normal band.

Rules:
- Only real measurements are read (`telemetry_averages`, aggregates of the `valido` readings
  of `telemetry_raw`). Gaps are never filled and simulation results are never mixed in: an
  hour without a reading is ``None``.
- Without sensors, the response says so (``sin_datos`` and ``mensaje``); there are no example
  cards.
- The normal band comes from the current rules: minimum and maximum pressure of `audit_rules`
  for the network, and chlorine of `quality_settings`. Flow has no band: only its trend is
  shown.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services.regulatory import RegulatoryService

NO_SENSORS_MESSAGE = (
    "Sin datos de sensores: esta red no tiene lecturas de telemetría en las últimas 24 horas. "
    "Las lecturas llegan por el conector SCADA o por POST /api/v1/telemetria/ingesta."
)

SERIES_HOURS = 24
"""Window of each card's series (hours)."""

OFFLINE_HOURS = 2
"""A sensor without readings for this many hours is marked 'sin conexión'."""

UNITS = {"presion": "mca", "caudal": "L/s", "cloro": "mg/L"}
NAMES = {"presion": "Presión", "caudal": "Caudal", "cloro": "Cloro residual"}

_SERIES_SQL = text("""
    SELECT node_id AS nodo_id, sensor_type AS tipo_sensor,
           date_bin('1 hour', window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hora,
           AVG(mean_value) AS valor, MIN(min_value) AS vmin, MAX(max_value) AS vmax,
           MAX(window_end) AS fin
      FROM telemetry_averages
     WHERE network_id = :red
       AND mean_value IS NOT NULL
       AND window_start > :desde
     GROUP BY node_id, sensor_type, hora
     ORDER BY node_id, sensor_type, hora
""")


def _bands(db: Session, network_id: int) -> dict[str, dict[str, Any]]:
    """Normal band by sensor type, with the rule it comes from."""
    thresholds = RegulatoryService(db).network_pressure_thresholds(network_id)
    cfg = db.execute(
        text(
            "SELECT chlorine_min_allowed AS cloro_min_admisible, chlorine_max_allowed AS cloro_max_admisible FROM quality_settings WHERE network_id = :r"
        ),
        {"r": network_id},
    ).first()
    return {
        "presion": {
            "min": thresholds["minima"]["valor"],
            "max": thresholds["maxima"]["valor"],
            "fuente": " · ".join(x for x in (thresholds["minima"]["regla"], thresholds["maxima"]["regla"]) if x)
            or None,
        },
        "cloro": {
            "min": float(cfg[0]) if cfg and cfg[0] is not None else None,
            "max": float(cfg[1]) if cfg and cfg[1] is not None else None,
            "fuente": "configuracion_calidad" if cfg else None,
        },
        "caudal": {"min": None, "max": None, "fuente": None},
    }


def _status(value: float | None, band: dict[str, Any], offline: bool) -> str:
    """normal · bajo · alto · offline. Below the band is an alarm for pressure and chlorine."""
    if offline or value is None:
        return "sin_conexion"
    if band["min"] is not None and value < band["min"]:
        return "bajo"
    if band["max"] is not None and value > band["max"]:
        return "alto"
    return "normal"


def _trend(values: list[float | None]) -> float | None:
    """Hourly slope (least squares) of the last 6 hours with data; None with fewer than 3."""
    points = [(i, v) for i, v in enumerate(values) if v is not None][-6:]
    if len(points) < 3:
        return None
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    den = sum((p[0] - mx) ** 2 for p in points)
    if den == 0:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in points) / den


def summary(db: Session, network_id: int, now: datetime | None = None) -> dict[str, Any]:
    """Sensor cards of the network ``network_id`` (last 24 h of real measurements)."""
    now = now or datetime.now(UTC)
    end = now.replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(hours=SERIES_HOURS - 1)
    hours = [start + timedelta(hours=i) for i in range(SERIES_HOURS)]
    rows = db.execute(_SERIES_SQL, {"red": network_id, "desde": start}).all()

    if not rows:
        return {"sin_datos": True, "mensaje": NO_SENSORS_MESSAGE, "horas": [], "sensores": []}

    bands = _bands(db, network_id)
    by_sensor: dict[tuple[str, str], dict[datetime, Any]] = defaultdict(dict)
    for f in rows:
        by_sensor[(f.nodo_id, f.tipo_sensor)][f.hora] = f

    coords = {
        f.id: (f.lon, f.lat)
        for f in db.execute(
            text("SELECT id, ST_X(geom) AS lon, ST_Y(geom) AS lat FROM nodes WHERE network_id = :r AND id = ANY(:ids)"),
            {"r": network_id, "ids": sorted({k[0] for k in by_sensor})},
        )
    }
    sensors = []
    for (node, kind), by_hour in sorted(by_sensor.items()):
        series = [float(by_hour[h].valor) if h in by_hour else None for h in hours]
        latest = max(by_hour.values(), key=lambda f: f.fin)
        offline = latest.fin < now - timedelta(hours=OFFLINE_HOURS)
        value = float(latest.valor) if latest.valor is not None else None
        band = bands.get(kind, {"min": None, "max": None, "fuente": None})
        with_value = [v for v in series if v is not None]
        sensors.append(
            {
                "nodo_id": node,
                "tipo": kind,
                "nombre": NAMES.get(kind, kind),
                "unidad": UNITS.get(kind, ""),
                "valor": value,
                "ultima_lectura": latest.fin.isoformat(),
                "serie": series,
                "minimo_24h": min(with_value) if with_value else None,
                "maximo_24h": max(with_value) if with_value else None,
                "tendencia_por_hora": _trend(series),
                "banda": band,
                "estado": _status(value, band, offline),
                "lon": coords.get(node, (None, None))[0],
                "lat": coords.get(node, (None, None))[1],
            }
        )

    return {
        "sin_datos": False,
        "mensaje": None,
        "horas": [h.isoformat() for h in hours],
        "sensores": sensors,
    }
