# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Pressure status of a network from its latest simulation (F9 step 0).

A single source for `/map`: the grouped pressure alerts left by `check_alerts` (F5) and the
thresholds of `RegulatoryService`. The screen used to contradict itself (F12 check on the
user's PC): the "bajo 15 mca" count read a pressure that Martin's tiles do not publish
(always 0) and "Sin alarmas" only looked at the AI alerts on telemetry, while the simulation
had a current alert with nodes between 3 and 5 mwc.

Now the panel, the counter in the top bar and the ■/▲ on the map come from here:
- each current grouped alert (source 'simulacion', active) gives its period, its threshold
  and its node count (its detail);
- the nodes of each alert come from the same query and threshold that `check_alerts` used on
  that period, so the map marks exactly the nodes the alert counts;
- without a current alert of a type, the count is 0 if the rule exists, or "sin regla" if it
  does not (e.g. a network without population for art. 61).
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.local_time import iso_utc
from api.core.stored_json import to_api
from api.services.regulatory import RegulatoryService

logger = logging.getLogger(__name__)


def _nodes_outside(
    db: Session, network_id: int, kind: str, threshold: float, start: str, end: str
) -> list[dict[str, Any]]:
    """Nodes outside the threshold in the period, with the query of `check_alerts`."""
    aggregated = "MIN(r.pressure)" if kind == "presion_baja" else "MAX(r.pressure)"
    comparison = "<" if kind == "presion_baja" else ">"
    order = "ASC" if kind == "presion_baja" else "DESC"
    rows = db.execute(
        text(f"""
        SELECT r.node_id, {aggregated} AS pressure
          FROM simulation_results r
          JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
         WHERE r.network_id = :network AND r.timestamp >= :ini AND r.timestamp < :end
           AND r.pressure IS NOT NULL AND n.type = 'junction'
         GROUP BY r.node_id
        HAVING {aggregated} {comparison} :threshold
         ORDER BY 2 {order}, 1
    """),
        {
            "network": network_id,
            "ini": datetime.fromisoformat(start),
            "end": datetime.fromisoformat(end),
            "threshold": threshold,
        },
    ).fetchall()
    return [{"node_id": f[0], "pressure_mwc": round(float(f[1]), 3)} for f in rows]


def network_pressure_status(db: Session, network_id: int) -> dict[str, Any]:
    """Current pressure counts, nodes and alerts of the network (see the module)."""
    thresholds = RegulatoryService(db).network_pressure_thresholds(network_id)
    alerts = (
        db.execute(
            text("""
        SELECT id, type, severity, description,
               suggested_action, created_at, detail
          FROM alerts
         WHERE network_id = :network AND is_active AND origin = 'simulacion' AND type IN ('presion_baja', 'presion_alta')
         ORDER BY created_at DESC, id DESC
    """),
            {"network": network_id},
        )
        .mappings()
        .all()
    )

    by_type: dict[str, dict[str, Any]] = {}
    for a in alerts:
        if a["type"] in by_type:
            continue  # the most recent of each type (check_alerts deactivates the previous ones)
        detail = a["detail"] or {}
        period = detail.get("periodo") or {}
        threshold = detail.get("umbral_mca")
        nodes: list[dict[str, Any]] = []
        if threshold is not None and period.get("inicio") and period.get("fin"):
            nodes = _nodes_outside(db, network_id, a["type"], float(threshold), period["inicio"], period["fin"])
        count_value = detail.get("nodos_afectados")
        if count_value is not None and len(nodes) != int(count_value):
            # The results of that period changed after the alert: it is said, not disguised.
            logger.warning(
                "Red %s: la alerta %s cuenta %s nodos y los resultados actuales dan %s",
                network_id,
                a["id"],
                count_value,
                len(nodes),
            )
        by_type[a["type"]] = {
            "alert_id": a["id"],
            "count": int(count_value) if count_value is not None else len(nodes),
            "evaluated": detail.get("nodos_evaluados"),
            "threshold_mwc": threshold,
            "rule": detail.get("regla"),
            "period": to_api(period) or None,
            "nodes": nodes,
            "nodes_match": count_value is None or len(nodes) == int(count_value),
        }

    def summary(kind: str, key: str) -> dict[str, Any]:
        rule = thresholds[key]
        if kind in by_type:
            return {**by_type[kind], "without_rule": False}
        if rule.get("valor") is None:
            return {
                "count": None,
                "without_rule": True,
                "note": rule.get("nota"),
                "nodes": [],
                "threshold_mwc": None,
                "evaluated": None,
                "period": None,
            }
        return {
            "count": 0,
            "without_rule": False,
            "nodes": [],
            "threshold_mwc": rule.get("valor"),
            "evaluated": None,
            "period": None,
        }

    return {
        "network_id": network_id,
        "source": "Alertas agrupadas de la última simulación (F5) con los umbrales de las reglas de auditoría",
        "thresholds": {"minimum": thresholds["minima"].get("valor"), "maximum": thresholds["maxima"].get("valor")},
        "below_minimum": summary("presion_baja", "minima"),
        "above_maximum": summary("presion_alta", "maxima"),
        "alerts": [
            {
                "id": a["id"],
                "type": a["type"],
                "severity": a["severity"],
                "description": a["description"],
                "suggested_action": a["suggested_action"],
                "created_at": iso_utc(a["created_at"]),
                "period": to_api((a["detail"] or {}).get("periodo")),
                "affected_nodes": (a["detail"] or {}).get("nodos_afectados"),
                "worst": to_api((a["detail"] or {}).get("peores", [])),
            }
            for a in alerts
            if by_type.get(a["type"], {}).get("alert_id") == a["id"]
        ],
    }
