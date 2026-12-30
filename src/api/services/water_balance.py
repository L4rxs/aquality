# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""History of the water balance (NRW) per network (F10b)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.services.analytics.rules import balance_thresholds

_QUERY = """
    SELECT b.timestamp, m.name, b.inflow_ls,
           b.billed_flow_ls,
           CASE WHEN b.nrw_source = 'macromedicion' THEN b.lost_flow_ls END,
           CASE WHEN b.nrw_source = 'macromedicion' THEN b.nrw_pct END,
           b.min_night_flow_l_conn_day
    FROM water_balance b
    JOIN networks m ON b.network_id = m.id
"""


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def nrw_history(db: Session, code: str | None) -> dict[str, Any]:
    """
    Last 24 records of the network ``code`` or, without a code, the last 48 of all of them.

    A non-existent network is a 404; without records it says so (no zeros).
    Thresholds come from ``audit_rules`` (never hardcoded). The loss and the NRW are only given when they were
    measured: the model cannot measure them, and the figures it left before E1c2 were an error of the calculation.
    """
    thresholds = balance_thresholds(db)
    limit = thresholds.critical_nrw_pct
    if code:
        if db.execute(text("SELECT 1 FROM networks WHERE code = :c"), {"c": code}).first() is None:
            raise DomainError(404, "Red hidráulica no encontrada")
        rows = db.execute(text(_QUERY + " WHERE m.code = :c ORDER BY b.timestamp DESC LIMIT 24"), {"c": code}).all()
    else:
        rows = db.execute(text(_QUERY + " ORDER BY b.timestamp DESC LIMIT 48")).all()

    if not rows:
        return {
            "message": "Sin datos de balance aún. Ejecute la tarea Celery compute_water_balance.",
            "nrw_limit_pct": limit,
            "data": [],
        }
    data = [
        {
            "timestamp": r[0].isoformat(),
            "network": r[1],
            "inflow_ls": _number(r[2]),
            "billed_ls": _number(r[3]),
            "lost_ls": _number(r[4]),
            "nrw_pct": _number(r[5]),
            "technical_alert": limit is not None and r[5] is not None and float(r[5]) > limit,
            "simulated_min_demand_lps": _number(r[6]),
        }
        for r in rows
    ]
    return {"total": len(data), "nrw_limit_pct": limit, "data": data}
