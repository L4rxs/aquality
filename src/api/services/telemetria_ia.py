# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Datos de sensores para la IA (F5): la IA solo corre sobre telemetría real.

Antes, N-HiTS y STUMPY se entrenaban y detectaban sobre `resultados_simulacion`,
es decir, sobre salidas del propio modelo: "predecían" y "detectaban" el
modelo, no la red. Ahora la única fuente es `telemetria_promedios` (lecturas
'valido' de `telemetria_raw` agregadas por `telemetry_tasks`), llevada a series
horarias por sensor.

Si una red no tiene telemetría suficiente, los módulos de IA lo dicen con
`MENSAJE_SIN_SENSORES` y no generan alertas ni pronósticos.

Constantes de cantidad de datos (no son umbrales de presión):
- detección: `MIN_HORAS_DETECCION` horas con lectura de presión en los últimos
  `DIAS_DETECCION` días (48 h de patrón + 24 h a evaluar);
- pronóstico: `MIN_HORAS_PRONOSTICO` horas con lectura de caudal (14 días).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import text

MENSAJE_SIN_SENSORES = "Sin datos de sensores: la detección requiere telemetría real"
MENSAJE_SIN_SENSORES_PRONOSTICO = "Sin datos de sensores: el pronóstico requiere telemetría real"

DIAS_DETECCION = 7
MIN_HORAS_DETECCION = 72
DIAS_PRONOSTICO = 90
MIN_HORAS_PRONOSTICO = 336

_SERIES_SQL = text("""
    SELECT nodo_id,
           date_bin('1 hour', ventana_inicio, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS hora,
           AVG(valor_prom) AS valor
      FROM telemetria_promedios
     WHERE municipio_id = :red
       AND tipo_sensor = :tipo
       AND valor_prom IS NOT NULL
       AND ventana_inicio > NOW() - make_interval(days => :dias)
     GROUP BY nodo_id, hora
     ORDER BY nodo_id, hora
""")

_CONTEO_SQL = text("""
    SELECT nodo_id,
           COUNT(DISTINCT date_bin('1 hour', ventana_inicio, TIMESTAMPTZ '2000-01-01 00:00:00+00')) AS horas,
           MIN(ventana_inicio) AS desde, MAX(ventana_fin) AS hasta
      FROM telemetria_promedios
     WHERE municipio_id = :red
       AND tipo_sensor = :tipo
       AND valor_prom IS NOT NULL
       AND ventana_inicio > NOW() - make_interval(days => :dias)
     GROUP BY nodo_id
""")


def series_horarias(db, red_id: int, tipo: str, dias: int) -> Dict[str, List[Tuple[datetime, float]]]:
    """Serie horaria (promedio de las ventanas de cada hora) por sensor."""
    out: Dict[str, List[Tuple[datetime, float]]] = {}
    for f in db.execute(_SERIES_SQL, {"red": red_id, "tipo": tipo, "dias": dias}).mappings():
        out.setdefault(f["nodo_id"], []).append((f["hora"], float(f["valor"])))
    return out


def _cobertura(db, red_id: int, tipo: str, dias: int, minimo: int) -> Dict[str, Any]:
    filas = db.execute(_CONTEO_SQL, {"red": red_id, "tipo": tipo, "dias": dias}).mappings().all()
    aptos = sorted(f["nodo_id"] for f in filas if f["horas"] >= minimo)
    return {
        "sensores": len(filas),
        "sensores_suficientes": len(aptos),
        "nodos_suficientes": aptos,
        "horas_max": max((int(f["horas"]) for f in filas), default=0),
        "horas_requeridas": minimo,
        "ventana_dias": dias,
        "desde": min((f["desde"] for f in filas), default=None),
        "hasta": max((f["hasta"] for f in filas), default=None),
    }


def estado_telemetria(db, red_id: int) -> Dict[str, Any]:
    """
    ¿Puede la IA trabajar sobre esta red?

    `deteccion.disponible` exige al menos un sensor de presión con
    `MIN_HORAS_DETECCION` horas en los últimos `DIAS_DETECCION` días;
    `pronostico.disponible`, un sensor de caudal con `MIN_HORAS_PRONOSTICO`.
    """
    presion = _cobertura(db, red_id, "presion", DIAS_DETECCION, MIN_HORAS_DETECCION)
    caudal = _cobertura(db, red_id, "caudal", DIAS_PRONOSTICO, MIN_HORAS_PRONOSTICO)

    def _iso(v: Optional[datetime]):
        return v.isoformat() if v is not None else None

    for c in (presion, caudal):
        c["desde"], c["hasta"] = _iso(c["desde"]), _iso(c["hasta"])

    det = presion["sensores_suficientes"] > 0
    pro = caudal["sensores_suficientes"] > 0
    return {
        "red_id": red_id,
        "fuente": "telemetria_promedios",
        "deteccion": {
            "disponible": det,
            "mensaje": None if det else MENSAJE_SIN_SENSORES,
            "presion": presion,
        },
        "pronostico": {
            "disponible": pro,
            "mensaje": None if pro else MENSAJE_SIN_SENSORES_PRONOSTICO,
            "caudal": caudal,
        },
    }
