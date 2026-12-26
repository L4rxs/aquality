# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Ingestion of SCADA/IoT readings and twin-sensor fusion (F10b; it used to be in the router).

- Each reading must be from a node that exists in the twin: a reading of a non-existent node
  later broke the INSERT of averages (composite FK) for the whole 5 min batch (audit R3).
  Those are rejected and reported; the rest is stored.
- Readings outside the physical range arrive already flagged (`data_quality`) and are stored
  anyway, for auditing.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError


def ingest(db: Session, readings: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """
    Stores in ``telemetry_raw`` the readings of existing nodes and commits.

    Each reading has its network, node, date (with time zone), sensor type, value and data
    quality.
    """
    if not readings:
        raise DomainError(400, "Array de lecturas vacío")

    pairs = {(lec["red_id"], lec["nodo_id"]) for lec in readings}
    existing_items: set[tuple[int, str]] = set()
    for network_id in {m for m, _ in pairs}:
        ids = [n for m, n in pairs if m == network_id]
        rows = db.execute(
            text("SELECT id FROM nodes WHERE network_id = :m AND id = ANY(:ids)"), {"m": network_id, "ids": ids}
        ).all()
        existing_items.update((network_id, r[0]) for r in rows)

    errors: list[dict[str, Any]] = []
    valid: list[dict[str, Any]] = []
    for i, lec in enumerate(readings):
        if (lec["red_id"], lec["nodo_id"]) in existing_items:
            valid.append(lec)
        else:
            errors.append(
                {
                    "indice": i,
                    "nodo_id": lec["nodo_id"],
                    "red_id": lec["red_id"],
                    "error": "nodo_inexistente",
                }
            )

    if valid:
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
                for lec in valid
            ],
        )
        db.commit()

    return {
        "recibidos": len(readings) - len(errors),
        "rechazados": len(errors),
        "errores": errors,
        "timestamp": datetime.now(UTC).isoformat(),
    }


def fusion(db: Session, node_id: str, network_id: int) -> dict[str, Any]:
    """
    Last 24 windows of measured pressure against the simulated one at the hour that contains them.

    Exact time match: each 5 min window is compared with the simulated hour that contains it
    (``date_bin`` of 1 h). The JOIN used to have no time condition and mixed any hour (R3).
    """
    rows = db.execute(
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
        {"n": node_id, "m": network_id},
    ).all()
    return {
        "datos": [
            {"medido": r[0], "simulado": r[1], "delta": r[2], "tiempo": r[3].isoformat() if r[3] else None}
            for r in rows
        ]
    }
