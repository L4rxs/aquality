# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Ingesta de lecturas SCADA/IoT y fusión gemelo-sensor (F10b; antes en el router).

- Cada lectura debe ser de un nodo que exista en el gemelo: una lectura de un
  nodo inexistente rompía después el INSERT de promedios (FK compuesta) para
  todo el lote de 5 min (auditoría R3). Esas se rechazan y se informan; el
  resto se guarda.
- Las lecturas fuera de rango físico llegan ya marcadas (`calidad_dato`) y se
  guardan igual, para auditoría.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio


def ingerir(db: Session, lecturas: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """
    Guarda en ``telemetry_raw`` las lecturas de nodos existentes y confirma.

    Cada lectura trae ``red_id``, ``nodo_id``, ``timestamp`` (con zona),
    ``tipo_sensor``, ``valor`` y ``calidad_dato``.
    """
    if not lecturas:
        raise ErrorDeDominio(400, "Array de lecturas vacío")

    pares = {(lec["red_id"], lec["nodo_id"]) for lec in lecturas}
    existentes: set[tuple[int, str]] = set()
    for mun_id in {m for m, _ in pares}:
        ids = [n for m, n in pares if m == mun_id]
        filas = db.execute(
            text("SELECT id FROM nodes WHERE network_id = :m AND id = ANY(:ids)"), {"m": mun_id, "ids": ids}
        ).all()
        existentes.update((mun_id, r[0]) for r in filas)

    errores: list[dict[str, Any]] = []
    validas: list[dict[str, Any]] = []
    for i, lec in enumerate(lecturas):
        if (lec["red_id"], lec["nodo_id"]) in existentes:
            validas.append(lec)
        else:
            errores.append(
                {
                    "indice": i,
                    "nodo_id": lec["nodo_id"],
                    "red_id": lec["red_id"],
                    "error": "nodo_inexistente",
                }
            )

    if validas:
        db.execute(
            text("""
            INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value, data_quality)
            VALUES (:m, :n, :t, :tipo, :v, :c)
        """),
            [
                {
                    "m": lec["red_id"],
                    "n": lec["nodo_id"],
                    "t": lec["timestamp"].astimezone(UTC),
                    "tipo": lec["tipo_sensor"],
                    "v": lec["valor"],
                    "c": lec["calidad_dato"],
                }
                for lec in validas
            ],
        )
        db.commit()

    return {
        "recibidos": len(lecturas) - len(errores),
        "rechazados": len(errores),
        "errores": errores,
        "timestamp": datetime.now(UTC).isoformat(),
    }


def fusion(db: Session, nodo_id: str, red_id: int) -> dict[str, Any]:
    """
    Últimas 24 ventanas de presión medida contra la simulada en la hora que las contiene.

    Cruce temporal exacto: cada ventana de 5 min se compara con la hora
    simulada que la contiene (``date_bin`` de 1 h). Antes el JOIN no tenía
    condición de tiempo y mezclaba cualquier hora (R3).
    """
    filas = db.execute(
        text("""
        SELECT p.mean_value AS medido,
               r.pressure    AS simulado,
               p.mean_value - r.pressure AS delta,
               p.window_end AS tiempo
        FROM telemetry_averages p
        LEFT JOIN simulation_results r
            ON r.node_id = p.node_id
           AND r.network_id = p.network_id
           AND r.timestamp = date_bin('1 hour', p.window_start, TIMESTAMPTZ '2000-01-01 00:00:00+00')
        WHERE p.node_id = :n AND p.network_id = :m AND p.sensor_type = 'presion'
        ORDER BY p.window_end DESC
        LIMIT 24
    """),
        {"n": nodo_id, "m": red_id},
    ).all()
    return {
        "datos": [
            {"medido": r[0], "simulado": r[1], "delta": r[2], "tiempo": r[3].isoformat() if r[3] else None}
            for r in filas
        ]
    }
