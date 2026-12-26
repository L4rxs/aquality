# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Lectura de los resultados de calidad del agua (cloro residual y edad) de una red (F10b)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio


def _id_red(db: Session, codigo: str) -> int:
    mid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": codigo}).scalar()
    if mid is None:
        raise ErrorDeDominio(404, "Red hidráulica no encontrada")
    return int(mid)


def cloro_por_red(db: Session, codigo: str) -> dict[str, Any]:
    """Último resultado de calidad de cada nudo de la red ``codigo`` (hasta 5000); sin dato es ``None``, nunca 0."""
    filas = db.execute(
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
        {"m": _id_red(db, codigo)},
    ).all()

    def _num(v: Any) -> float | None:
        return float(v) if v is not None else None

    datos = [
        {
            "nodo": r[0],
            "timestamp": r[1].isoformat(),
            # Sin dato -> null (antes 0.0, que se leía como "agua sin cloro")
            "cloro_mg": _num(r[2]),
            "edad_h": _num(r[3]),
            "cumple": r[4],
            "alerta": r[5],
            "lat": _num(r[6]),
            "lon": _num(r[7]),
        }
        for r in filas
    ]
    cfg = db.execute(
        text("""
        SELECT chlorine_min_allowed AS cloro_min_admisible, chlorine_max_allowed AS cloro_max_admisible,
               max_water_age_hours AS edad_agua_max_horas
        FROM quality_settings WHERE network_id = :m
    """),
        {"m": _id_red(db, codigo)},
    ).first()
    banda = {
        "cloro_min": _num(cfg[0]) if cfg else None,
        "cloro_max": _num(cfg[1]) if cfg else None,
        "edad_max_h": _num(cfg[2]) if cfg else None,
    }
    # F24b: son resultados de la simulación de calidad del modelo, no muestras de laboratorio.
    return {"total": len(datos), "datos": datos, "banda": banda, "origen": "simulacion"}
