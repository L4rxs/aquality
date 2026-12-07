# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Lectura de los resultados de calidad del agua (cloro residual y edad) de una red (F10b)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio


def _id_red(db: Session, codigo: str) -> int:
    mid = db.execute(text("SELECT id FROM redes WHERE codigo = :c"), {"c": codigo}).scalar()
    if mid is None:
        raise ErrorDeDominio(404, "Red hidráulica no encontrada")
    return int(mid)


def cloro_por_red(db: Session, codigo: str) -> dict[str, Any]:
    """Último resultado de calidad de cada nudo de la red ``codigo`` (hasta 5000); sin dato es ``None``, nunca 0."""
    filas = db.execute(
        text("""
        SELECT * FROM (
            SELECT DISTINCT ON (c.nodo_id)
                   c.nodo_id, c.timestamp, c.cloro_residual, c.edad_agua_horas,
                   c.cumple_norma, c.tipo_alerta,
                   ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
            FROM resultados_calidad c
            LEFT JOIN nodos n ON n.red_id = c.red_id AND n.id = c.nodo_id
            WHERE c.red_id = :m
            ORDER BY c.nodo_id, c.timestamp DESC
        ) ultimo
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
        SELECT cloro_min_admisible, cloro_max_admisible, edad_agua_max_horas
        FROM configuracion_calidad WHERE red_id = :m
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
