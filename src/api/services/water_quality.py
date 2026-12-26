# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Reads the water quality results (residual chlorine and age) of a network (F10b)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError


def _network_id_for(db: Session, code: str) -> int:
    mid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": code}).scalar()
    if mid is None:
        raise DomainError(404, "Red hidráulica no encontrada")
    return int(mid)


def chlorine_by_network(db: Session, code: str) -> dict[str, Any]:
    """Latest quality result of each node of the network ``code`` (up to 5000); without data it is ``None``, never 0."""
    rows = db.execute(
        text("""
        SELECT node_id, timestamp, residual_chlorine, water_age_hours, is_compliant, alert_type, lat, lon FROM (
            SELECT DISTINCT ON (c.node_id)
                   c.node_id, c.timestamp, c.residual_chlorine, c.water_age_hours,
                   c.is_compliant, c.alert_type,
                   ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
            FROM quality_results c
            LEFT JOIN nodes n ON n.network_id = c.network_id AND n.id = c.node_id
            WHERE c.network_id = :m
            ORDER BY c.node_id, c.timestamp DESC
        ) latest
        ORDER BY timestamp DESC LIMIT 5000
    """),
        {"m": _network_id_for(db, code)},
    ).all()

    def _num(v: Any) -> float | None:
        return float(v) if v is not None else None

    data = [
        {
            "nodo": r[0],
            "timestamp": r[1].isoformat(),
            # No data -> null (it used to be 0.0, which read as "water without chlorine")
            "cloro_mg": _num(r[2]),
            "edad_h": _num(r[3]),
            "cumple": r[4],
            "alerta": r[5],
            "lat": _num(r[6]),
            "lon": _num(r[7]),
        }
        for r in rows
    ]
    cfg = db.execute(
        text("""
        SELECT chlorine_min_allowed AS cloro_min_admisible, chlorine_max_allowed AS cloro_max_admisible,
               max_water_age_hours AS edad_agua_max_horas
        FROM quality_settings WHERE network_id = :m
    """),
        {"m": _network_id_for(db, code)},
    ).first()
    band = {
        "cloro_min": _num(cfg[0]) if cfg else None,
        "cloro_max": _num(cfg[1]) if cfg else None,
        "edad_max_h": _num(cfg[2]) if cfg else None,
    }
    # F24b: these are results of the model's quality simulation, not laboratory samples.
    return {"total": len(data), "datos": data, "banda": band, "origen": "simulacion"}
