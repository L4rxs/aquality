# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Historial del balance hídrico (IANC) por red (F10b)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio

_CONSULTA = """
    SELECT b.timestamp, m.name AS nombre, b.inflow_ls AS caudal_entrada_ls,
           b.billed_flow_ls AS caudal_facturado_ls, b.lost_flow_ls AS caudal_perdido_ls,
           b.nrw_pct AS ianc_pct, b.regulatory_alert AS alerta_regulatoria
    FROM water_balance b
    JOIN networks m ON b.network_id = m.id
"""


def historial_ianc(db: Session, codigo: str | None) -> dict[str, Any]:
    """
    Últimos 24 registros de la red ``codigo`` o, sin código, los últimos 48 de todas.

    Una red inexistente es un 404; sin registros se dice tal cual (sin ceros).
    """
    if codigo:
        if db.execute(text("SELECT 1 FROM networks WHERE code = :c"), {"c": codigo}).first() is None:
            raise ErrorDeDominio(404, "Red hidráulica no encontrada")
        filas = db.execute(
            text(_CONSULTA + " WHERE m.code = :c ORDER BY b.timestamp DESC LIMIT 24"), {"c": codigo}
        ).all()
    else:
        filas = db.execute(text(_CONSULTA + " ORDER BY b.timestamp DESC LIMIT 48")).all()

    if not filas:
        return {
            "mensaje": "Sin datos de balance aún. Ejecute la tarea Celery calcular_balance_hidrico.",
            "datos": [],
        }
    datos = [
        {
            "timestamp": r[0].isoformat(),
            "red": r[1],
            "entrada_ls": float(r[2]),
            "facturado_ls": float(r[3]),
            "perdido_ls": float(r[4]),
            "ianc_pct": float(r[5]),
            "alerta_sspd": r[6],
        }
        for r in filas
    ]
    return {"total": len(datos), "datos": datos}
