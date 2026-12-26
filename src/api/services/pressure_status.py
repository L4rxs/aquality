# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Pressure status of a network from its latest simulation (F9 step 0).

A single source for `/mapa`: the grouped pressure alerts left by `check_alerts` (F5) and the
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
        SELECT r.node_id AS nodo_id, {aggregated} AS presion
          FROM simulation_results r
          JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
         WHERE r.network_id = :red AND r.timestamp >= :ini AND r.timestamp < :fin
           AND r.pressure IS NOT NULL AND n.type = 'junction'
         GROUP BY r.node_id
        HAVING {aggregated} {comparison} :umbral
         ORDER BY 2 {order}, 1
    """),
        {
            "red": network_id,
            "ini": datetime.fromisoformat(start),
            "fin": datetime.fromisoformat(end),
            "umbral": threshold,
        },
    ).fetchall()
    return [{"nodo_id": f[0], "presion_mca": round(float(f[1]), 3)} for f in rows]


def network_pressure_status(db: Session, network_id: int) -> dict[str, Any]:
    """Current pressure counts, nodes and alerts of the network (see the module)."""
    thresholds = RegulatoryService(db).network_pressure_thresholds(network_id)
    alerts = (
        db.execute(
            text("""
        SELECT id, type AS tipo, severity AS severidad, description AS descripcion,
               suggested_action AS accion_sugerida, created_at, detail AS detalle
          FROM alerts
         WHERE network_id = :red AND is_active AND origin = 'simulacion' AND type IN ('presion_baja', 'presion_alta')
         ORDER BY created_at DESC, id DESC
    """),
            {"red": network_id},
        )
        .mappings()
        .all()
    )

    by_type: dict[str, dict[str, Any]] = {}
    for a in alerts:
        if a["tipo"] in by_type:
            continue  # the most recent of each type (check_alerts deactivates the previous ones)
        detail = a["detalle"] or {}
        period = detail.get("periodo") or {}
        threshold = detail.get("umbral_mca")
        nodes: list[dict[str, Any]] = []
        if threshold is not None and period.get("inicio") and period.get("fin"):
            nodes = _nodes_outside(db, network_id, a["tipo"], float(threshold), period["inicio"], period["fin"])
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
        by_type[a["tipo"]] = {
            "alerta_id": a["id"],
            "conteo": int(count_value) if count_value is not None else len(nodes),
            "evaluados": detail.get("nodos_evaluados"),
            "umbral_mca": threshold,
            "regla": detail.get("regla"),
            "periodo": period or None,
            "nodos": nodes,
            "nodos_coinciden": count_value is None or len(nodes) == int(count_value),
        }

    def summary(kind: str, key: str) -> dict[str, Any]:
        rule = thresholds[key]
        if kind in by_type:
            return {**by_type[kind], "sin_regla": False}
        if rule.get("valor") is None:
            return {
                "conteo": None,
                "sin_regla": True,
                "nota": rule.get("nota"),
                "nodos": [],
                "umbral_mca": None,
                "evaluados": None,
                "periodo": None,
            }
        return {
            "conteo": 0,
            "sin_regla": False,
            "nodos": [],
            "umbral_mca": rule.get("valor"),
            "evaluados": None,
            "periodo": None,
        }

    return {
        "red_id": network_id,
        "fuente": "Alertas agrupadas de la última simulación (F5) con los umbrales de auditoria_reglas",
        "umbrales": {"minima": thresholds["minima"].get("valor"), "maxima": thresholds["maxima"].get("valor")},
        "bajo_minimo": summary("presion_baja", "minima"),
        "sobre_maximo": summary("presion_alta", "maxima"),
        "alertas": [
            {
                "id": a["id"],
                "tipo": a["tipo"],
                "severidad": a["severidad"],
                "descripcion": a["descripcion"],
                "accion_sugerida": a["accion_sugerida"],
                "creada_en": iso_utc(a["created_at"]),
                "periodo": (a["detalle"] or {}).get("periodo"),
                "nodos_afectados": (a["detalle"] or {}).get("nodos_afectados"),
                "peores": (a["detalle"] or {}).get("peores", []),
            }
            for a in alerts
            if by_type.get(a["tipo"], {}).get("alerta_id") == a["id"]
        ],
    }
