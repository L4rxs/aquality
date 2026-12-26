# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Resumen de sensores de una red para el módulo de telemetría (F24b).

Una tarjeta por sensor (nodo + tipo de medida) con su último valor, la serie
horaria de las últimas 24 h, la tendencia y el estado frente a la banda normal.

Reglas:
- Solo se leen mediciones reales (`telemetry_averages`, agregados de las
  lecturas `valido` de `telemetry_raw`). Nunca se completan huecos ni se
  mezclan resultados de la simulación: una hora sin lectura es ``None``.
- Sin sensores, la respuesta lo dice (``sin_datos`` y ``mensaje``); no hay
  tarjetas de ejemplo.
- La banda normal sale de las reglas vigentes: presión mínima y máxima de
  `audit_rules` según la red, y cloro de `quality_settings`. El caudal
  no tiene banda: solo se muestra su tendencia.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services.normativo import ServicioNormativo

MENSAJE_SIN_SENSORES = (
    "Sin datos de sensores: esta red no tiene lecturas de telemetría en las últimas 24 horas. "
    "Las lecturas llegan por el conector SCADA o por POST /api/v1/telemetria/ingesta."
)

HORAS_SERIE = 24
"""Ventana de la serie de cada tarjeta (horas)."""

HORAS_SIN_CONEXION = 2
"""Un sensor sin lecturas en este número de horas se marca 'sin conexión'."""

UNIDADES = {"presion": "mca", "caudal": "L/s", "cloro": "mg/L"}
NOMBRES = {"presion": "Presión", "caudal": "Caudal", "cloro": "Cloro residual"}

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


def _bandas(db: Session, red_id: int) -> dict[str, dict[str, Any]]:
    """Banda normal por tipo de sensor, con la regla de la que sale."""
    umbrales = ServicioNormativo(db).umbrales_presion_red(red_id)
    cfg = db.execute(
        text(
            "SELECT chlorine_min_allowed AS cloro_min_admisible, chlorine_max_allowed AS cloro_max_admisible FROM quality_settings WHERE network_id = :r"
        ),
        {"r": red_id},
    ).first()
    return {
        "presion": {
            "min": umbrales["minima"]["valor"],
            "max": umbrales["maxima"]["valor"],
            "fuente": " · ".join(x for x in (umbrales["minima"]["regla"], umbrales["maxima"]["regla"]) if x) or None,
        },
        "cloro": {
            "min": float(cfg[0]) if cfg and cfg[0] is not None else None,
            "max": float(cfg[1]) if cfg and cfg[1] is not None else None,
            "fuente": "configuracion_calidad" if cfg else None,
        },
        "caudal": {"min": None, "max": None, "fuente": None},
    }


def _estado(valor: float | None, banda: dict[str, Any], sin_conexion: bool) -> str:
    """normal · bajo · alto · sin_conexion. Fuera de banda por abajo es alarma en presión y cloro."""
    if sin_conexion or valor is None:
        return "sin_conexion"
    if banda["min"] is not None and valor < banda["min"]:
        return "bajo"
    if banda["max"] is not None and valor > banda["max"]:
        return "alto"
    return "normal"


def _tendencia(valores: list[float | None]) -> float | None:
    """Pendiente por hora (mínimos cuadrados) de las últimas 6 horas con dato; None con menos de 3."""
    puntos = [(i, v) for i, v in enumerate(valores) if v is not None][-6:]
    if len(puntos) < 3:
        return None
    n = len(puntos)
    mx = sum(p[0] for p in puntos) / n
    my = sum(p[1] for p in puntos) / n
    den = sum((p[0] - mx) ** 2 for p in puntos)
    if den == 0:
        return None
    return sum((p[0] - mx) * (p[1] - my) for p in puntos) / den


def resumen(db: Session, red_id: int, ahora: datetime | None = None) -> dict[str, Any]:
    """Tarjetas de sensor de la red ``red_id`` (últimas 24 h de mediciones reales)."""
    ahora = ahora or datetime.now(UTC)
    fin = ahora.replace(minute=0, second=0, microsecond=0)
    inicio = fin - timedelta(hours=HORAS_SERIE - 1)
    horas = [inicio + timedelta(hours=i) for i in range(HORAS_SERIE)]
    filas = db.execute(_SERIES_SQL, {"red": red_id, "desde": inicio}).all()

    if not filas:
        return {"sin_datos": True, "mensaje": MENSAJE_SIN_SENSORES, "horas": [], "sensores": []}

    bandas = _bandas(db, red_id)
    por_sensor: dict[tuple[str, str], dict[datetime, Any]] = defaultdict(dict)
    for f in filas:
        por_sensor[(f.nodo_id, f.tipo_sensor)][f.hora] = f

    coords = {
        f.id: (f.lon, f.lat)
        for f in db.execute(
            text("SELECT id, ST_X(geom) AS lon, ST_Y(geom) AS lat FROM nodes WHERE network_id = :r AND id = ANY(:ids)"),
            {"r": red_id, "ids": sorted({k[0] for k in por_sensor})},
        )
    }
    sensores = []
    for (nodo, tipo), por_hora in sorted(por_sensor.items()):
        serie = [float(por_hora[h].valor) if h in por_hora else None for h in horas]
        ultima = max(por_hora.values(), key=lambda f: f.fin)
        sin_conexion = ultima.fin < ahora - timedelta(hours=HORAS_SIN_CONEXION)
        valor = float(ultima.valor) if ultima.valor is not None else None
        banda = bandas.get(tipo, {"min": None, "max": None, "fuente": None})
        con_dato = [v for v in serie if v is not None]
        sensores.append(
            {
                "nodo_id": nodo,
                "tipo": tipo,
                "nombre": NOMBRES.get(tipo, tipo),
                "unidad": UNIDADES.get(tipo, ""),
                "valor": valor,
                "ultima_lectura": ultima.fin.isoformat(),
                "serie": serie,
                "minimo_24h": min(con_dato) if con_dato else None,
                "maximo_24h": max(con_dato) if con_dato else None,
                "tendencia_por_hora": _tendencia(serie),
                "banda": banda,
                "estado": _estado(valor, banda, sin_conexion),
                "lon": coords.get(nodo, (None, None))[0],
                "lat": coords.get(nodo, (None, None))[1],
            }
        )

    return {
        "sin_datos": False,
        "mensaje": None,
        "horas": [h.isoformat() for h in horas],
        "sensores": sensores,
    }
