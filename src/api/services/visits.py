# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Field visit plans prepared from the office (F12).

There is no offline app (PLAN_MAESTRO §1.2): the office chooses what to measure and where, the
crew does it and the reading is recorded in /field against the plan.

- Suggestions with their reason, all from evidence stored in the database:
    * N0/N1 confidence and width of the Monte Carlo band (node_confidence);
    * audit findings on users of the existing network (connections of extensions whose target
      is the network);
    * current grouped alerts (F5) and their worst nodes;
    * nodes affected in recent shutdown analyses (F4).
  The engineer removes and adds points by hand.
- Expected pressure: simulation of the active model at the planned time of the visit (hour of
  the pattern), with a Monte Carlo p05–p95 band at that same hour (task simulate_visit_plan).
  If there is none, "Sin simulación para esa hora": it is never estimated nor taken from
  another hour.
- Read-only link: random token (256 bits) limited to one plan, with an expiry date and
  revocable. Only its SHA-256 is stored; it travels in the URL's fragment. Every use and
  rejection goes to access_logs.
- Closing: what was covered, what is pending and the resulting change in confidence.

Synchronous SQLAlchemy Core with text() and dictionary parameters.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api

TZ = ZoneInfo("America/Bogota")
DEFAULT_SUGGESTIONS = 15
MAX_POINTS = 60
SHUTDOWN_WINDOW_DAYS = 30
# F27b: suggestions within this distance are the same measurement point in the field (they overlapped on the map); they
# are grouped into the one with the most evidence.
GROUPING_RADIUS_M = 15.0
LINK_DEFAULT_DAYS = int(os.getenv("VISITA_ENLACE_DIAS", "7"))
LINK_MAX_DAYS = 90
DEFAULT_INSTRUMENT = "Manómetro"
NO_SIMULATION = "Sin simulación para esa hora"
SHUTDOWN_AFFECTED = {
    "sin_servicio": "sin servicio",
    "bajo_minimo": "queda bajo la presión mínima",
    "empeora_bajo_minimo": "ya bajo la mínima y empeora",
}
LEVEL_TEXT = {0: "N0 · topología", 1: "N1 · simulado", 2: "N2 · calibrado", 3: "N3 · validado en campo"}


class PlanError(DomainError):
    """Broken rule of a visit plan (422 by default); the API answers it in RFC 9457."""

    def __init__(self, message: str, http_status: int = 422):
        super().__init__(http_status, message)
        self.http_status = http_status


def _mwc(v: float | None, d: int = 1) -> str:
    if v is None:
        return "Sin datos"
    return f"{float(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".") + " mca"


def _f(v) -> float | None:
    return round(float(v), 4) if v is not None else None


def local_hour(date: datetime) -> int:
    if date.tzinfo is None:
        raise PlanError("La fecha de la visita debe incluir zona horaria")
    return date.astimezone(TZ).hour


def public_base_url() -> str:
    """Public origin of the frontend (in production, Caddy's own domain)."""
    base = os.getenv("PUBLIC_URL") or os.getenv("PUBLIC_API_URL") or "http://localhost:3000"
    return base.rstrip("/")


def link_url(token: str) -> str:
    # The token goes in the fragment: the browser does not send it to the server and it does not end up in the logs of
    # Caddy or the API.
    return f"{public_base_url()}/visit#t={token}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ─────────────────────────────── Network and nodes ──────────────────────────


def network(db: Session, network_id: int) -> dict:
    r = (
        db.execute(
            text("SELECT id, code, name, population, is_demo FROM networks WHERE id = :r"),
            {"r": network_id},
        )
        .mappings()
        .first()
    )
    if not r:
        raise PlanError("Red hidráulica no encontrada", 404)
    return dict(r)


def _valid_nodes(db: Session, network_id: int, ids: list[str]) -> dict[str, dict]:
    if not ids:
        return {}
    rows = db.execute(
        text("""
        SELECT n.id, n.type, ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon, c.level
          FROM nodes n
          LEFT JOIN node_confidence c ON c.network_id = n.network_id AND c.node_id = n.id
         WHERE n.network_id = :r AND n.is_active AND n.id = ANY(:ids)
    """),
        {"r": network_id, "ids": list(ids)},
    ).mappings()
    return {x["id"]: dict(x) for x in rows}


# ─────────────────────────────── Sugerencias ────────────────────────────────


def _confidence_reasons(db: Session, network_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT c.node_id, c.level, c.estimated_min_pressure,
               c.estimated_max_pressure, c.reference_hour
          FROM node_confidence c
          JOIN nodes n ON n.network_id = c.network_id AND n.id = c.node_id
         WHERE c.network_id = :r AND n.is_active AND n.type = 'junction'
    """),
            {"r": network_id},
        )
        .mappings()
        .all()
    )
    with_band = sorted(
        [x for x in rows if x["estimated_min_pressure"] is not None and x["estimated_max_pressure"] is not None],
        key=lambda x: float(x["estimated_max_pressure"]) - float(x["estimated_min_pressure"]),
        reverse=True,
    )
    max_width = (
        float(with_band[0]["estimated_max_pressure"]) - float(with_band[0]["estimated_min_pressure"])
        if with_band
        else 0.0
    )
    position_name = {x["node_id"]: i + 1 for i, x in enumerate(with_band)}
    for x in rows:
        level = int(x["level"])
        if level > 1:
            continue
        c = cand.setdefault(x["node_id"], {"reasons": [], "score": 0.0})
        c["score"] += 3.0 if level == 0 else 2.0
        if x["node_id"] in position_name:
            width = float(x["estimated_max_pressure"]) - float(x["estimated_min_pressure"])
            c["score"] += 3.0 * (width / max_width if max_width > 0 else 0.0)
            hour = f" a las {int(x['reference_hour']):02d}:00" if x["reference_hour"] is not None else ""
            c["reasons"].append(
                {
                    "tipo": "confianza",
                    "texto": (
                        f"{LEVEL_TEXT[level]} y banda Monte Carlo de {_mwc(width)} "
                        f"(p05 {_mwc(x['estimated_min_pressure'])} – p95 {_mwc(x['estimated_max_pressure'])}{hour}); "
                        f"puesto {position_name[x['node_id']]} de {len(with_band)} por ancho de banda en la red."
                    ),
                    "nivel": level,
                    "ancho_banda_mca": round(width, 3),
                }
            )
        else:
            c["reasons"].append(
                {
                    "tipo": "confianza",
                    "texto": f"{LEVEL_TEXT[level]}: nunca se ha medido; sin banda Monte Carlo calculada.",
                    "nivel": level,
                    "ancho_banda_mca": None,
                }
            )


def _audit_reasons(db: Session, network_id: int, cand: dict[str, dict]) -> None:
    # Findings on EXISTING users of the network (connection of an extension): only the latest completed run of each
    # project whose target is this network.
    rows = (
        db.execute(
            text("""
        WITH ult AS (
            SELECT DISTINCT ON (r.project_id) r.id, r.project_id, r.completed_at, r.public_id,
                   r.model_version_id, p.name
              FROM audit_runs r JOIN audit_projects p ON p.id = r.project_id
             WHERE p.target_network_id = :r AND r.status = 'completado'
             ORDER BY r.project_id, r.completed_at DESC NULLS LAST
        )
        SELECT f.element_id, f.severity, f.message,
               f.rule_code, u.id AS run_id, u.public_id, u.name
          FROM audit_findings f JOIN ult u ON u.id = f.run_id
          JOIN nodes n ON n.network_id = :r AND n.id = f.element_id AND n.is_active
          JOIN networks m ON m.id = :r
         WHERE f.element_type = 'red_existente' AND f.severity IN ('incumple', 'advertencia')
           -- F27b: un dictamen anulado (sin otro firmado de la misma corrida) ya no es evidencia
           AND NOT (
               EXISTS (SELECT 1 FROM signed_documents d
                        WHERE d.type = 'dictamen_auditoria' AND d.reference_id = u.id AND d.status = 'anulado')
               AND NOT EXISTS (SELECT 1 FROM signed_documents d
                        WHERE d.type = 'dictamen_auditoria' AND d.reference_id = u.id AND d.status = 'firmado')
           )
           -- ni una corrida sobre otra versión del modelo de la red: el defecto pudo corregirse
           AND (u.model_version_id IS NULL OR m.model_version_id IS NULL
                OR u.model_version_id = m.model_version_id)
    """),
            {"r": network_id},
        )
        .mappings()
        .all()
    )
    for x in rows:
        c = cand.setdefault(x["element_id"], {"reasons": [], "score": 0.0})
        c["score"] += 4.0 if x["severity"] == "incumple" else 2.0
        mark = "■ Incumple" if x["severity"] == "incumple" else "▲ Advertencia"
        c["reasons"].append(
            {
                "tipo": "auditoria",
                "severidad": x["severity"],
                "texto": f"Auditoría «{x['name']}» ({x['public_id'] or x['run_id']}): {mark}. {x['message']}",
            }
        )


def _alert_reasons(db: Session, network_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT id, type, node_id, description, detail, origin,
               created_at
          FROM alerts
         WHERE network_id = :r AND is_active = TRUE
           AND COALESCE(origin, 'simulacion') IN ('simulacion', 'telemetria', 'ia_telemetria', 'analitica')
    """),
            {"r": network_id},
        )
        .mappings()
        .all()
    )
    valid = {
        r[0] for r in db.execute(text("SELECT id FROM nodes WHERE network_id = :r AND is_active"), {"r": network_id})
    }
    for a in rows:
        det = a["detail"] if isinstance(a["detail"], dict) else (json.loads(a["detail"]) if a["detail"] else {})
        nodes = []
        if a["node_id"]:
            nodes.append((a["node_id"], None))
        for p in det.get("peores") or []:
            nodes.append((p.get("nodo_id"), p.get("presion_mca")))
        source = "telemetría" if (a["origin"] or "").find("telemetria") >= 0 else "simulación"
        why = "entre los peores nodos"
        if a["origin"] == "analitica":  # E1b: one sensor against its own baseline, not a ranking of nodes
            source, why = ANALYTICS_SOURCE, "posible fuga por verificar"
        # F24d (D-M2b-2): name for people, never the internal code
        name = alert_type_name(a["type"])
        kind = name[:1].lower() + name[1:]
        for nid, p in nodes:
            if nid not in valid:
                continue
            c = cand.setdefault(nid, {"reasons": [], "score": 0.0})
            c["score"] += 3.0
            value = f" ({_mwc(p)})" if p is not None else ""
            c["reasons"].append(
                {
                    "tipo": "alerta",
                    "alerta_id": a["id"],
                    "tipo_alerta": a["type"],
                    "origen_alerta": source,
                    "texto": f"Alerta vigente de {kind} por {source} #{a['id']}: {why}{value}.",
                }
            )


def _shutdown_reasons(db: Session, network_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT id, created_at, result
          FROM async_tasks
         WHERE task_type = 'cierre' AND network_id = :r AND status = 'COMPLETED'
           AND created_at > NOW() - make_interval(days => :d) AND result IS NOT NULL
         ORDER BY created_at DESC LIMIT 10
    """),
            {"r": network_id, "d": SHUTDOWN_WINDOW_DAYS},
        )
        .mappings()
        .all()
    )
    valid = {
        r[0]
        for r in db.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND is_active AND type = 'junction'"), {"r": network_id}
        )
    }
    seen = set()  # the same stretch analysed several times counts once (the most recent)
    for t in rows:
        res = t["result"] if isinstance(t["result"], dict) else json.loads(t["result"])
        if res.get("estado") != "completado":
            continue
        date = t["created_at"].astimezone(TZ).strftime("%d-%m-%Y")
        stretch = res.get("tuberia_id")
        if stretch in seen:
            continue
        seen.add(stretch)
        for n in res.get("nodos") or []:
            if n.get("estado") not in SHUTDOWN_AFFECTED or n.get("id") not in valid:
                continue
            c = cand.setdefault(n["id"], {"reasons": [], "score": 0.0})
            c["score"] += 2.0
            c["reasons"].append(
                {
                    "tipo": "cierre",
                    "texto": (
                        f"Análisis de cierre de la tubería {res.get('tuberia_id')} ({date}): "
                        f"{SHUTDOWN_AFFECTED[n['estado']]} en la simulación."
                    ),
                }
            )


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance on the sphere (haversine), in metres."""
    r = 6_371_000.0
    f1, f2 = math.radians(lat1), math.radians(lat2)
    df, dl = f2 - f1, math.radians(lon2 - lon1)
    a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def group_nearby(items: list[dict], radius_m: float = GROUPING_RADIUS_M) -> tuple[list[dict], int]:
    """F27b: each suggestion (already ordered by evidence) absorbs those within ``radius_m``.

    The one that stays keeps its score and lists in ``nearby`` the grouped nodes with their
    distance, so the crew knows that measurement also covers them. Without coordinates nothing is
    grouped.
    """
    chosen_items: list[dict] = []
    grouped_items = 0
    for s in items:
        s.setdefault("nearby", [])
        if s.get("lat") is not None and s.get("lon") is not None:
            nearby = next(
                (
                    (e, d)
                    for e in chosen_items
                    if e.get("lat") is not None
                    and e.get("lon") is not None
                    and (d := distance_m(s["lat"], s["lon"], e["lat"], e["lon"])) < radius_m
                ),
                None,
            )
            if nearby:
                e, d = nearby
                e["nearby"].append({"node_id": s["node_id"], "distance_m": round(d, 1)})
                grouped_items += 1
                continue
        chosen_items.append(s)
    return chosen_items, grouped_items


def suggest(db: Session, network_id: int, limit: int = DEFAULT_SUGGESTIONS) -> dict:
    network(db, network_id)
    cand: dict[str, dict] = {}
    _confidence_reasons(db, network_id, cand)
    _audit_reasons(db, network_id, cand)
    _alert_reasons(db, network_id, cand)
    _shutdown_reasons(db, network_id, cand)
    info = _valid_nodes(db, network_id, list(cand))
    items = []
    for nid, c in cand.items():
        if nid not in info:
            continue
        items.append(
            {
                "node_id": nid,
                "score": round(c["score"], 3),
                "reasons": group_reasons(c["reasons"]),
                "level": info[nid]["level"],
                "lat": _f(info[nid]["lat"]),
                "lon": _f(info[nid]["lon"]),
            }
        )
    items.sort(key=lambda x: (-x["score"], x["node_id"]))
    items, grouped_items = group_nearby(items)
    band = (
        db.execute(
            text("""
        SELECT COUNT(*) FILTER (WHERE estimated_min_pressure IS NOT NULL) FROM node_confidence WHERE network_id = :r
    """),
            {"r": network_id},
        ).scalar()
        or 0
    )
    return {
        "network_id": network_id,
        "candidates": len(items),
        "suggestions": items[:limit],
        "nodes_with_band": int(band),
        "grouped": grouped_items,
        "criterion": (
            "Confianza N0/N1 y ancho de la banda Monte Carlo, hallazgos de auditoría sobre la red "
            "(sin dictámenes anulados ni corridas sobre otra versión del modelo), "
            "alertas vigentes y nodos afectados en cierres de los últimos "
            f"{SHUTDOWN_WINDOW_DAYS} días. Ordenado por la suma de esa evidencia; los nodos a menos de "
            f"{GROUPING_RADIUS_M:.0f} m de uno con más evidencia se agrupan en él (un solo punto en campo)."
        ),
    }


# ─────────────────────────────── Planes ─────────────────────────────────────


def _plan(db: Session, plan_id: int) -> dict:
    p = db.execute(text("SELECT * FROM visit_plans WHERE id = :p"), {"p": plan_id}).mappings().first()
    if not p:
        raise PlanError("Plan de visita no encontrado", 404)
    return dict(p)


def _open_plan(db: Session, plan_id: int) -> dict:
    """Plan that admits changes, locked until the transaction ends. Every edit starts here.

    The plan is locked before its points, in the same order as ``simulate``: the other way round, editing or removing a
    point while the simulation stores its result ends in a deadlock.
    """
    # NO KEY: a reading that references the plan does not have to wait
    db.execute(text("SELECT 1 FROM visit_plans WHERE id = :p FOR NO KEY UPDATE"), {"p": plan_id})
    p = _plan(db, plan_id)
    if p["status"] != "abierto":
        raise PlanError("El plan está cerrado: no admite cambios", 409)
    return p


def _touch(db: Session, plan_id: int, resimulate: bool) -> None:
    db.execute(
        text("""
        UPDATE visit_plans SET updated_at = NOW(),
               simulation_status = CASE WHEN :s THEN 'pendiente' ELSE simulation_status END,
               simulation_error = CASE WHEN :s THEN NULL ELSE simulation_error END
         WHERE id = :p
    """),
        {"p": plan_id, "s": resimulate},
    )
    if resimulate:
        db.execute(
            text("""
            UPDATE visit_plan_points SET expected_pressure_mwc = NULL, band_min_mwc = NULL, band_max_mwc = NULL
             WHERE plan_id = :p
        """),
            {"p": plan_id},
        )


def _insert_points(
    db: Session,
    plan: dict,
    nodes: list[str],
    reasons: dict[str, list],
    source: dict[str, str],
    access: dict[str, str] | None = None,
    instrument: dict[str, str] | None = None,
) -> int:
    info = _valid_nodes(db, plan["network_id"], nodes)
    missing = [n for n in nodes if n not in info]
    if missing:
        raise PlanError(f"Nodos que no existen o no están activos en la red: {', '.join(missing[:10])}", 404)
    not_junction = [n for n in nodes if info[n]["type"] != "junction"]
    if not_junction:
        raise PlanError(f"Solo se miden nudos de consumo (no tanques ni embalses): {', '.join(not_junction)}", 422)
    current_items = db.execute(
        text("SELECT COUNT(*), COALESCE(MAX(sort_order), 0) FROM visit_plan_points WHERE plan_id = :p"),
        {"p": plan["id"]},
    ).one()
    if current_items[0] + len(nodes) > MAX_POINTS:
        raise PlanError(f"Un plan admite hasta {MAX_POINTS} puntos", 422)
    order = int(current_items[1])
    new_items = 0
    for n in nodes:
        order += 1
        r = db.execute(
            text("""
            INSERT INTO visit_plan_points (plan_id, network_id, node_id, sort_order, origin, reasons, access,
                                              instrument, initial_level)
            VALUES (:p, :r, :n, :o, :origin, CAST(:m AS JSONB), :a, :i, :level)
            ON CONFLICT (plan_id, node_id) DO NOTHING
            RETURNING id
        """),
            {
                "p": plan["id"],
                "r": plan["network_id"],
                "n": n,
                "o": order,
                "origin": source.get(n, "manual"),
                "m": json.dumps(reasons.get(n, []), ensure_ascii=False),
                "a": (access or {}).get(n),
                "i": (instrument or {}).get(n) or DEFAULT_INSTRUMENT,
                "level": info[n]["level"],
            },
        ).scalar()
        new_items += r is not None
    return new_items


def create_plan(
    db: Session,
    *,
    network_id: int,
    name: str,
    visit_date: datetime,
    notes: str | None,
    nodes: list[str] | None,
    limit: int,
    user_id: int | None,
) -> dict:
    from api.services.confidence import levels_summary

    network(db, network_id)
    hour = local_hour(visit_date)
    suggestion = suggest(db, network_id, limit=MAX_POINTS)
    by_node = {s["node_id"]: s["reasons"] for s in suggestion["suggestions"]}
    if nodes is None:
        chosen_items = [s["node_id"] for s in suggestion["suggestions"][:limit]]
        source = {n: "sugerido" for n in chosen_items}
    else:
        chosen_items = list(dict.fromkeys(n.strip() for n in nodes if n and n.strip()))
        source = {n: ("sugerido" if n in by_node else "manual") for n in chosen_items}
    if not chosen_items:
        raise PlanError(
            "El plan necesita al menos un punto: no hay sugerencias para esta red; agregue nodos a mano", 422
        )
    plan_id = db.execute(
        text("""
        INSERT INTO visit_plans (network_id, name, visit_date, notes, simulation_hour, initial_confidence, created_by)
        VALUES (:r, :n, :f, :notes, :h, CAST(:c AS JSONB), :u) RETURNING id
    """),
        {
            "r": network_id,
            "n": name.strip(),
            "f": visit_date,
            "notes": notes,
            "h": hour,
            "c": json.dumps(levels_summary(db, network_id)),
            "u": user_id,
        },
    ).scalar()
    _insert_points(db, {"id": plan_id, "network_id": network_id}, chosen_items, by_node, source)
    return {"id": plan_id}


def update_plan(
    db: Session,
    plan_id: int,
    *,
    name: str | None,
    visit_date: datetime | None,
    notes: str | None,
    given_notes: bool,
) -> bool:
    p = _open_plan(db, plan_id)
    resimulate = False
    if visit_date is not None:
        hour = local_hour(visit_date)
        resimulate = hour != p["simulation_hour"]
        db.execute(
            text("UPDATE visit_plans SET visit_date = :f, simulation_hour = :h WHERE id = :p"),
            {"f": visit_date, "h": hour, "p": plan_id},
        )
    if name is not None:
        db.execute(text("UPDATE visit_plans SET name = :n WHERE id = :p"), {"n": name.strip(), "p": plan_id})
    if given_notes:
        db.execute(text("UPDATE visit_plans SET notes = :n WHERE id = :p"), {"n": notes, "p": plan_id})
    _touch(db, plan_id, resimulate)
    return resimulate


def add_point(db: Session, plan_id: int, node_id: str, access: str | None, instrument: str | None) -> None:
    p = _open_plan(db, plan_id)
    suggestion = {s["node_id"]: s["reasons"] for s in suggest(db, p["network_id"], limit=MAX_POINTS)["suggestions"]}
    node_id = node_id.strip()
    if db.execute(
        text("SELECT 1 FROM visit_plan_points WHERE plan_id = :p AND node_id = :n"), {"p": plan_id, "n": node_id}
    ).fetchone():
        raise PlanError(f"El nodo {node_id} ya está en el plan", 409)
    _insert_points(
        db,
        p,
        [node_id],
        suggestion,
        {node_id: "manual"},
        {node_id: access} if access else None,
        {node_id: instrument} if instrument else None,
    )
    _touch(db, plan_id, True)


def update_point(
    db: Session, plan_id: int, point_id: int, access: str | None, granted_access: bool, instrument: str | None
) -> None:
    _open_plan(db, plan_id)
    if not db.execute(
        text("SELECT 1 FROM visit_plan_points WHERE id = :i AND plan_id = :p"), {"i": point_id, "p": plan_id}
    ).fetchone():
        raise PlanError("Punto no encontrado en el plan", 404)
    if granted_access:
        db.execute(
            text("UPDATE visit_plan_points SET access = :a WHERE id = :i"),
            {"a": (access or "").strip() or None, "i": point_id},
        )
    if instrument is not None:
        db.execute(
            text("UPDATE visit_plan_points SET instrument = :x WHERE id = :i"),
            {"x": instrument.strip() or DEFAULT_INSTRUMENT, "i": point_id},
        )
    _touch(db, plan_id, False)


def remove_point(db: Session, plan_id: int, point_id: int) -> None:
    _open_plan(db, plan_id)
    n = db.execute(
        text("SELECT node_id FROM visit_plan_points WHERE id = :i AND plan_id = :p"),
        {"i": point_id, "p": plan_id},
    ).scalar()
    if n is None:
        raise PlanError("Punto no encontrado en el plan", 404)
    if db.execute(
        text("SELECT 1 FROM field_measurements WHERE visit_plan_id = :p AND node_id = :n"), {"p": plan_id, "n": n}
    ).fetchone():
        raise PlanError(f"El punto {n} ya tiene lecturas registradas contra el plan: no se puede quitar", 409)
    db.execute(text("DELETE FROM visit_plan_points WHERE id = :i"), {"i": point_id})
    _touch(db, plan_id, False)


def list_plans(db: Session, network_id: int) -> list[dict]:
    rows = (
        db.execute(
            text("""
        SELECT p.id, p.name, p.visit_date, p.status,
               p.simulation_status, p.created_at, p.closed_at,
               u.username AS created_by,
               (SELECT COUNT(*) FROM visit_plan_points x WHERE x.plan_id = p.id) AS points,
               (SELECT COUNT(DISTINCT m.node_id) FROM field_measurements m
                  JOIN visit_plan_points x ON x.plan_id = p.id AND x.node_id = m.node_id
                 WHERE m.visit_plan_id = p.id) AS covered
          FROM visit_plans p LEFT JOIN users u ON u.id = p.created_by
         WHERE p.network_id = :r ORDER BY p.created_at DESC LIMIT 100
    """),
            {"r": network_id},
        )
        .mappings()
        .all()
    )
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "visit_date": r["visit_date"].isoformat(),
            "status": r["status"],
            "simulation_status": r["simulation_status"],
            "created_at": r["created_at"].isoformat(),
            "closed_at": r["closed_at"].isoformat() if r["closed_at"] else None,
            "created_by": r["created_by"],
            "points": int(r["points"]),
            "covered": int(r["covered"]),
        }
        for r in rows
    ]


def active_model_sha(network_code: str) -> str | None:
    from api.services.audit.opinion import file_sha256
    from api.tasks.scenarios import _get_base_inp_path

    path = _get_base_inp_path(network_code)
    return file_sha256(path) if path and os.path.exists(path) else None


def _simulation_status(p: dict, current_sha: str | None) -> dict:
    hour = p["simulation_hour"]
    base = {
        "status": p["simulation_status"],
        "hour": hour,
        "model_sha256": p["simulation_model_sha256"],
        "computed_at": p["simulated_at"].isoformat() if p["simulated_at"] else None,
        "assumptions": to_api(p["simulation_assumptions"]),
        "is_current": False,
        "reason": None,
    }
    if p["simulation_status"] == "lista":
        if current_sha and p["simulation_model_sha256"] != current_sha:
            base["reason"] = f"{NO_SIMULATION}: el modelo activo cambió después de simular el plan; vuelva a simular."
        else:
            base["is_current"] = True
    elif p["simulation_status"] in ("pendiente", "ejecutando"):
        base["reason"] = f"{NO_SIMULATION}: la simulación del plan a las {hour:02d}:00 está en curso."
    else:
        base["reason"] = f"{NO_SIMULATION}: {p['simulation_error'] or 'la simulación del plan falló'}."
    return base


def _readings(db: Session, plan_id: int) -> dict[str, dict]:
    rows = (
        db.execute(
            text("""
        SELECT DISTINCT ON (m.node_id) m.node_id, m.id, m.measured_at,
               m.pressure_mwc, m.simulated_pressure_mwc,
               m.delta_mwc, m.instrument_code, m.capture_type,
               u.username,
               (SELECT COUNT(*) FROM field_measurements z WHERE z.visit_plan_id = :p AND z.node_id = m.node_id) AS n
          FROM field_measurements m LEFT JOIN users u ON u.id = m.field_worker_id
         WHERE m.visit_plan_id = :p
         ORDER BY m.node_id, m.measured_at DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    return {
        r["node_id"]: {
            "measurement_id": r["id"],
            "measured_at": r["measured_at"].isoformat(),
            "pressure_mwc": _f(r["pressure_mwc"]),
            "simulated_pressure_mwc": _f(r["simulated_pressure_mwc"]),
            "delta_mwc": _f(r["delta_mwc"]),
            "instrument_code": r["instrument_code"],
            "capture_type": r["capture_type"],
            "field_operator": r["username"],
            "readings": int(r["n"]),
        }
        for r in rows
    }


# F24d (D-M2b-1, D-M2b-2): name for people of each alert type (the same as
# frontend/aquality-web/src/hooks/useActiveAlerts.ts, TYPE_NAME); never the internal code.
ALERT_TYPE_NAME = {
    "presion_baja": "Presión baja",
    "presion_alta": "Presión alta",
    "rotura_probable": "Rotura probable",
    "demanda_anomala": "Demanda anómala",
    "patron_atipico": "Patrón atípico",
    "cloro_bajo": "Cloro bajo",
    "sin_servicio": "Sin servicio",
    "desviacion_telemetria": "Desviación entre telemetría y modelo",
    "caudal_nocturno_alto": "Caudal nocturno alto",
    "residuo_persistente": "Posible fuga por diferencia con el modelo",
}
ANALYTICS_SOURCE = "analítica"

_ALERT_REASON = re.compile(r"^Alerta vigente de (?P<tipo>.+?) por (?P<origen>.+?) #(?P<id>\d+)\b")
_MWC_VALUE = re.compile(r"\((-?[\d.]*\d(?:,\d+)?) mca\)")


def alert_type_name(kind: str) -> str:
    """Name for people of an alert type (code or text already translated)."""
    if kind in ALERT_TYPE_NAME:
        return ALERT_TYPE_NAME[kind]
    t = kind.replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def _ids_txt(ids: list[int]) -> str:
    ids = sorted(ids)
    if len(ids) <= 3:
        return ", ".join(f"#{i}" for i in ids)
    return f"#{ids[0]}, #{ids[1]} … #{ids[-1]}"


def group_reasons(reasons: list[dict] | None) -> list[dict]:
    """Groups a point's alert reasons by type and source, with their count (F24d).

    A point can accumulate dozens of alerts of the same type (D-M2b-1: 38 telemetry deviations at
    one node): instead of one line per alert, one per type
    ("Desviación entre telemetría y modelo × 38: …"). It also reads the reasons stored before
    F24d, which only have the text. The other reasons change neither content nor order.
    """
    output: list[dict] = []
    groups: dict[tuple[str, str], dict] = {}
    for m in reasons or []:
        # Those already grouped (F24d suggestions stored in a plan) go through as they are
        if m.get("tipo") != "alerta" or "conteo" in m:
            output.append(m)
            continue
        found = _ALERT_REASON.match(m.get("texto") or "")
        kind = m.get("tipo_alerta") or (found["tipo"] if found else "alerta")
        source = m.get("origen_alerta") or (found["origen"] if found else "simulación")
        aid = m.get("alerta_id") if m.get("alerta_id") is not None else (int(found["id"]) if found else None)
        key = (alert_type_name(kind), source)
        g = groups.get(key)
        if g is None:
            g = {
                "tipo": "alerta",
                "nombre": key[0],
                "origen_alerta": source,
                "alerta_ids": [],
                "valores": [],
                "base": m,
            }
            groups[key] = g
            output.append(g)
        if aid is not None and aid not in g["alerta_ids"]:
            g["alerta_ids"].append(aid)
        v = _MWC_VALUE.search(m.get("texto") or "")
        if v:
            g["valores"].append(float(v.group(1).replace(".", "").replace(",", ".")))
    out: list[dict] = []
    for m in output:
        if "base" not in m:
            out.append(m)
            continue
        n = max(len(m["alerta_ids"]), 1)
        values = m["valores"]
        if values:
            lo, hi = min(values), max(values)
            value = f" ({_mwc(lo)})" if lo == hi else f" ({_mwc(lo)} a {_mwc(hi)})"
        else:
            value = ""
        is_analytics = m["origen_alerta"] == ANALYTICS_SOURCE
        why = "posible fuga por verificar" if is_analytics else "el nodo está entre los peores"
        if n == 1:
            ids = f" {_ids_txt(m['alerta_ids'])}" if m["alerta_ids"] else ""
            text_value = f"{m['nombre']}: alerta vigente por {m['origen_alerta']}{ids}; {why}{value}."
        else:
            text_value = (
                f"{m['nombre']} × {n}: alertas vigentes por {m['origen_alerta']} ({_ids_txt(m['alerta_ids'])}); "
                f"{why}{value}."
            )
        out.append(
            {
                "tipo": "alerta",
                "tipo_alerta": m["base"].get("tipo_alerta"),
                "nombre": m["nombre"],
                "origen_alerta": m["origen_alerta"],
                "conteo": n,
                "alerta_ids": sorted(m["alerta_ids"]),
                "texto": text_value,
            }
        )
    return out


def point_reasons(
    reasons: list[dict] | None, band_min: float | None, band_max: float | None, hour: int | None
) -> list[dict]:
    """
    Reasons of a point as they are shown (panel, link and PDF).

    The reasons are stored when the plan is created, with the band of `node_confidence` (peak
    hour) if there was one. The plan later computes its own band at the time of the visit. So that
    the text does not contradict the row (F12 check: "sin banda Monte Carlo" next to a band), the
    confidence reason without a band is rewritten with the plan's band when there is one. Repeated
    texts are also removed, keeping the order.
    """
    output: list[dict] = []
    seen: set = set()
    for m in reasons or []:
        m = dict(m)
        if (
            m.get("tipo") == "confianza"
            and m.get("ancho_banda_mca") is None
            and band_min is not None
            and band_max is not None
        ):
            level = m.get("nivel")
            prefix = LEVEL_TEXT.get(int(level), f"N{level}") if level is not None else "Confianza baja"
            at_hour = f" a las {int(hour):02d}:00" if hour is not None else " a la hora de la visita"
            m["texto"] = (
                f"{prefix}: nunca se ha medido; banda Monte Carlo del plan{at_hour} de "
                f"{_mwc(float(band_max) - float(band_min))} "
                f"(p05 {_mwc(band_min)} – p95 {_mwc(band_max)})."
            )
            m["ancho_banda_mca"] = round(float(band_max) - float(band_min), 3)
        text_value = (m.get("texto") or "").strip()
        if text_value in seen:
            continue
        seen.add(text_value)
        output.append(m)
    # F24d (D-M2b-2): one line per alert type, with its count and its name for people
    return group_reasons(output)


def plan_points(db: Session, plan: dict, current: bool, reason: str | None) -> list[dict]:
    rows = (
        db.execute(
            text("""
        SELECT x.*, ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon, c.level AS current_level
          FROM visit_plan_points x
          JOIN nodes n ON n.network_id = x.network_id AND n.id = x.node_id
          LEFT JOIN node_confidence c ON c.network_id = x.network_id AND c.node_id = x.node_id
         WHERE x.plan_id = :p ORDER BY x.sort_order, x.id
    """),
            {"p": plan["id"]},
        )
        .mappings()
        .all()
    )
    out = []
    for i, x in enumerate(rows, start=1):
        has_it = current and x["expected_pressure_mwc"] is not None
        reasons = point_reasons(
            x["reasons"],
            _f(x["band_min_mwc"]) if has_it else None,
            _f(x["band_max_mwc"]) if has_it else None,
            plan.get("simulation_hour"),
        )
        out.append(
            {
                "id": x["id"],
                "number": i,
                "node_id": x["node_id"],
                "origin": x["origin"],
                "reasons": reasons,
                "access": x["access"],
                "instrument": x["instrument"],
                "lat": _f(x["lat"]),
                "lon": _f(x["lon"]),
                "expected_pressure_mwc": _f(x["expected_pressure_mwc"]) if has_it else None,
                "band_min_mwc": _f(x["band_min_mwc"]) if has_it else None,
                "band_max_mwc": _f(x["band_max_mwc"]) if has_it else None,
                "without_simulation": None
                if has_it
                else (reason or f"{NO_SIMULATION}: el nodo no tiene resultado a esa hora."),
                "initial_level": x["initial_level"],
                "current_level": x["current_level"],
            }
        )
    return out


def plan_detail(db: Session, plan_id: int) -> dict:
    """Plan for the API: the reasons of each point are stored in Spanish and translated here, when responding."""
    d = plan_data(db, plan_id)
    return {**d, "points": [{**x, "reasons": to_api(x["reasons"])} for x in d["points"]]}


def plan_data(db: Session, plan_id: int) -> dict:
    p = _plan(db, plan_id)
    r = network(db, p["network_id"])
    sim = _simulation_status(p, active_model_sha(r["code"]))
    pts = plan_points(db, p, sim["is_current"], sim["reason"])
    lect = _readings(db, plan_id)
    for x in pts:
        x["reading"] = lect.get(x["node_id"])
    covered = [x for x in pts if x["reading"]]
    links = (
        db.execute(
            text("""
        SELECT e.id, e.created_at, e.expires_at, e.revoked_at,
               e.last_used_at, e.use_count, u.username
          FROM visit_plan_links e LEFT JOIN users u ON u.id = e.created_by
         WHERE e.plan_id = :p ORDER BY e.created_at DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    now = datetime.now(UTC)
    users: dict[Any, Any] = {
        row[0]: row[1]
        for row in db.execute(
            text("SELECT id, username FROM users WHERE id = ANY(:ids)"),
            {"ids": [i for i in (p["created_by"], p["closed_by"]) if i]},
        ).fetchall()
    }
    return {
        "id": p["id"],
        "name": p["name"],
        "notes": p["notes"],
        "status": p["status"],
        "network": {
            "id": r["id"],
            "code": r["code"],
            "name": r["name"],
            "is_demo": bool(r.get("is_demo")),
        },
        "visit_date": p["visit_date"].isoformat(),
        "local_hour": p["simulation_hour"],
        "created_by": users.get(p["created_by"]),
        "created_at": p["created_at"].isoformat(),
        "closed_by": users.get(p["closed_by"]),
        "closed_at": p["closed_at"].isoformat() if p["closed_at"] else None,
        "simulation": sim,
        "points": pts,
        "coverage": {"total": len(pts), "covered": len(covered), "pending": len(pts) - len(covered)},
        "initial_confidence": to_api(p["initial_confidence"]),
        "closing_summary": to_api(p["closing_summary"]),
        "links": [
            {
                "id": e["id"],
                "created_at": e["created_at"].isoformat(),
                "expires_at": e["expires_at"].isoformat(),
                "revoked_at": e["revoked_at"].isoformat() if e["revoked_at"] else None,
                "last_used_at": e["last_used_at"].isoformat() if e["last_used_at"] else None,
                "use_count": e["use_count"],
                "created_by": e["username"],
                "is_current": e["revoked_at"] is None and e["expires_at"] > now,
            }
            for e in links
        ],
    }


# ─────────────────────────────── Simulation ─────────────────────────────────


def simulate(db: Session, plan_id: int, inp_path: str, sha: str) -> dict:
    """Simulates the model at the plan's local time and stores pressure and band per point."""
    from api.services.confidence import compute_montecarlo_band

    p = _plan(db, plan_id)
    hour = int(p["simulation_hour"])
    levels: dict[Any, Any] = {
        row[0]: row[1]
        for row in db.execute(
            text("SELECT node_id, level FROM node_confidence WHERE network_id = :r"),
            {"r": p["network_id"]},
        ).fetchall()
    }
    # F24d (D-M2b-4): no open transaction while it simulates, and within the task's limit (180 s)
    db.commit()
    res = compute_montecarlo_band(inp_path, levels, target_hour=hour, budget_s=120)
    # The plan is locked before its points, in the same order as a cascading delete: the other way round, deleting the
    # plan while the simulation finishes ends in a deadlock (S0)
    db.execute(text("SELECT 1 FROM visit_plans WHERE id = :p FOR UPDATE"), {"p": plan_id})
    points = [
        r[0] for r in db.execute(text("SELECT node_id FROM visit_plan_points WHERE plan_id = :p"), {"p": plan_id})
    ]
    without = []
    for n in points:
        v = res["banda"].get(n)
        if v is None:
            without.append(n)
            continue
        db.execute(
            text("""
            UPDATE visit_plan_points SET expected_pressure_mwc = :ref, band_min_mwc = :pmin, band_max_mwc = :pmax
             WHERE plan_id = :p AND node_id = :n
        """),
            {"ref": round(v[2], 4), "pmin": round(v[0], 4), "pmax": round(v[1], 4), "p": plan_id, "n": n},
        )
    assumption = dict(res["supuestos"])
    assumption["nota"] = (
        "Presión del modelo activo a la hora prevista (hora del patrón del .inp) y banda p05–p95 "
        "Monte Carlo a esa hora. Es una simulación, no una medición."
    )
    db.execute(
        text("""
        UPDATE visit_plans SET simulation_status = 'lista', simulation_model_sha256 = :sha,
               simulation_assumptions = CAST(:s AS JSONB), simulation_error = NULL, simulated_at = NOW()
         WHERE id = :p
    """),
        {"sha": sha, "s": json.dumps(assumption), "p": plan_id},
    )
    db.commit()
    return {"plan_id": plan_id, "hora": hour, "puntos": len(points), "sin_resultado": without}


# ─────────────────────────────── Enlaces ────────────────────────────────────


def token_from_seed(seed: str) -> str:
    """
    Public token of a link from its seed (F10a step 0):
    HMAC-SHA256 with the SECRET_KEY, in unpadded URL base64 (43 characters,
    256 bits, like `secrets.token_urlsafe(32)`). Without the key, the seed
    stored in the database is no use for opening the plan.
    """
    from api.core.security import SECRET_KEY

    key = (SECRET_KEY or "").encode("utf-8")
    signature = hmac.new(key, b"aquality:enlace-visita:" + seed.encode("ascii"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")


def create_link(db: Session, plan_id: int, day_count: int, user_id: int | None) -> dict:
    _open_plan(db, plan_id)
    if not 1 <= day_count <= LINK_MAX_DAYS:
        raise PlanError(f"La vigencia debe estar entre 1 y {LINK_MAX_DAYS} días", 422)
    seed = secrets.token_hex(32)
    token = token_from_seed(seed)
    expires_at = datetime.now(UTC) + timedelta(days=day_count)
    eid = db.execute(
        text("""
        INSERT INTO visit_plan_links (plan_id, token_sha256, token_seed, created_by, expires_at)
        VALUES (:p, :h, :s, :u, :v) RETURNING id
    """),
        {"p": plan_id, "h": hash_token(token), "s": seed, "u": user_id, "v": expires_at},
    ).scalar()
    return {"id": eid, "token": token, "url": link_url(token), "expires_at": expires_at.isoformat()}


def reprintable_link(db: Session, plan_id: int) -> dict | None:
    """
    The plan's most recent current link that the server can write again (it has a seed and its
    token matches the current SECRET_KEY), or None. Links from before F10a have no seed.
    """
    rows = (
        db.execute(
            text("""
        SELECT id, token_sha256, token_seed, expires_at FROM visit_plan_links
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() AND token_seed IS NOT NULL
         ORDER BY created_at DESC, id DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    for f in rows:
        token = token_from_seed(f["token_seed"])
        if hmac.compare_digest(hash_token(token), f["token_sha256"].strip()):
            return {"id": f["id"], "token": token, "url": link_url(token), "expires_at": f["expires_at"].isoformat()}
    return None


def current_links(db: Session, plan_id: int) -> list[int]:
    """Ids of the plan's current links (neither revoked nor expired)."""
    return [
        r[0]
        for r in db.execute(
            text("""
        SELECT id FROM visit_plan_links
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() ORDER BY id
    """),
            {"p": plan_id},
        ).all()
    ]


def renew_link(db: Session, plan_id: int, day_count: int, user_id: int | None) -> dict:
    """
    "Generar enlace nuevo": revokes every current link of the plan and creates one. Returns the
    new link with `revoked` (ids). It does not commit the transaction.
    """
    _open_plan(db, plan_id)
    revoked_count = [
        r[0]
        for r in db.execute(
            text("""
        UPDATE visit_plan_links SET revoked_at = NOW(), revoked_by = :u
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() RETURNING id
    """),
            {"p": plan_id, "u": user_id},
        ).all()
    ]
    new_item = create_link(db, plan_id, day_count, user_id)
    return {**new_item, "revoked": sorted(revoked_count)}


def link_from_token(db: Session, plan_id: int, token: str) -> dict | None:
    e = (
        db.execute(
            text("""
        SELECT id, expires_at FROM visit_plan_links
         WHERE plan_id = :p AND token_sha256 = :h AND revoked_at IS NULL AND expires_at > NOW()
    """),
            {"p": plan_id, "h": hash_token(token)},
        )
        .mappings()
        .first()
    )
    return dict(e) if e else None


def revoke_link(db: Session, plan_id: int, link_id: int, user_id: int | None) -> None:
    n = db.execute(
        text("""
        UPDATE visit_plan_links SET revoked_at = NOW(), revoked_by = :u
         WHERE id = :e AND plan_id = :p AND revoked_at IS NULL RETURNING id
    """),
        {"e": link_id, "p": plan_id, "u": user_id},
    ).scalar()
    if n is None:
        raise PlanError("Enlace no encontrado o ya revocado", 404)


def resolve_token(db: Session, token: str) -> dict | None:
    """Current link of the token (or None). Records its use."""
    if not token or len(token) > 200:
        return None
    e = (
        db.execute(
            text("""
        UPDATE visit_plan_links SET use_count = use_count + 1, last_used_at = NOW()
         WHERE token_sha256 = :h AND revoked_at IS NULL AND expires_at > NOW()
         RETURNING id, plan_id, expires_at, organization_id
    """),
            {"h": hash_token(token)},
        )
        .mappings()
        .first()
    )
    db.commit()
    return dict(e) if e else None


def public_view(db: Session, plan_id: int, expires_at: datetime) -> dict:
    """Only what the crew needs to measure: no users, links or readings."""
    d = plan_data(db, plan_id)
    return {
        "name": d["name"],
        "network": d["network"]["name"],
        "is_demo": bool(d["network"]["is_demo"]),
        "visit_date": d["visit_date"],
        "local_hour": d["local_hour"],
        "notes": d["notes"],
        "status": d["status"],
        "simulation": {
            "is_current": d["simulation"]["is_current"],
            "reason": d["simulation"]["reason"],
            "hour": d["simulation"]["hour"],
        },
        "link_expires_at": expires_at.isoformat(),
        "points": [
            {
                "number": x["number"],
                "node_id": x["node_id"],
                "lat": x["lat"],
                "lon": x["lon"],
                "access": x["access"],
                "instrument": x["instrument"],
                "expected_pressure_mwc": x["expected_pressure_mwc"],
                "band_min_mwc": x["band_min_mwc"],
                "band_max_mwc": x["band_max_mwc"],
                "without_simulation": x["without_simulation"],
                "reasons": [m.get("texto") for m in (x["reasons"] or [])],
            }
            for x in d["points"]
        ],
    }


# ─────────────────────────────── Readings and closing ───────────────────────


def validate_reading(db: Session, plan_id: int, network_id: int, node_id: str) -> None:
    p = db.execute(text("SELECT network_id, status FROM visit_plans WHERE id = :p"), {"p": plan_id}).fetchone()
    if not p:
        raise PlanError("Plan de visita no encontrado", 404)
    if int(p[0]) != int(network_id):
        raise PlanError("El plan de visita es de otra red", 422)
    if p[1] != "abierto":
        raise PlanError("El plan de visita está cerrado: registre la lectura sin plan o en un plan abierto", 409)
    if not db.execute(
        text("SELECT 1 FROM visit_plan_points WHERE plan_id = :p AND node_id = :n"), {"p": plan_id, "n": node_id}
    ).fetchone():
        raise PlanError(f"El nodo {node_id} no es un punto del plan de visita", 422)


def close_plan(db: Session, plan_id: int, confirm_pending: bool, user_id: int | None) -> dict:
    from api.services.confidence import levels_summary, recompute_levels

    p = _open_plan(db, plan_id)
    recompute_levels(db, p["network_id"])
    d = plan_data(db, plan_id)
    pending = [x["node_id"] for x in d["points"] if not x["reading"]]
    if pending and not confirm_pending:
        raise PlanError(
            f"Quedan {len(pending)} puntos sin lectura ({', '.join(pending[:10])}). "
            "Confirme que cierra el plan con pendientes.",
            409,
        )
    deltas = [x["reading"]["delta_mwc"] for x in d["points"] if x["reading"] and x["reading"]["delta_mwc"] is not None]
    by_point = [
        {
            "nodo_id": x["node_id"],
            "nivel_inicial": x["initial_level"],
            "nivel_final": x["current_level"],
            "cubierto": x["reading"] is not None,
            "comparada": bool(x["reading"] and x["reading"]["delta_mwc"] is not None),
            "delta_mca": x["reading"]["delta_mwc"] if x["reading"] else None,
        }
        for x in d["points"]
    ]
    final = levels_summary(db, p["network_id"])
    summary = {
        "puntos": len(by_point),
        "cubiertos": len(by_point) - len(pending),
        "pendientes": pending,
        "comparados": len(deltas),
        "sin_comparar": [x["nodo_id"] for x in by_point if x["cubierto"] and not x["comparada"]],
        "nuevos_n3": [
            x["nodo_id"]
            for x in by_point
            if x["nivel_final"] == 3 and (x["nivel_inicial"] is None or x["nivel_inicial"] < 3)
        ],
        "en_n3": sum(1 for x in by_point if x["nivel_final"] == 3),
        "mae_mca": round(sum(abs(v) for v in deltas) / len(deltas), 4) if deltas else None,
        "sesgo_mca": round(sum(deltas) / len(deltas), 4) if deltas else None,
        "por_punto": by_point,
        "red_antes": (p["initial_confidence"] or {}).get("conteo"),
        "red_despues": final["conteo"],
        "porcentaje_n3_antes": (p["initial_confidence"] or {}).get("porcentaje_validado_campo"),
        "porcentaje_n3_despues": final["porcentaje_validado_campo"],
        "nota": "Un punto pasa a N3 solo si su lectura se comparó con la simulación guardada de su misma hora.",
    }
    db.execute(
        text("""
        UPDATE visit_plans SET status = 'cerrado', closed_by = :u, closed_at = NOW(),
               closing_summary = CAST(:r AS JSONB), updated_at = NOW()
         WHERE id = :p
    """),
        {"u": user_id, "r": json.dumps(summary), "p": plan_id},
    )
    revoked_count = db.execute(
        text("""
        UPDATE visit_plan_links SET revoked_at = NOW(), revoked_by = :u
         WHERE plan_id = :p AND revoked_at IS NULL RETURNING id
    """),
        {"u": user_id, "p": plan_id},
    ).fetchall()
    db.commit()
    summary["enlaces_revocados"] = len(revoked_count)
    return summary


# ─────────────────────────────── Croquis ────────────────────────────────────


def network_geometry(db: Session, network_id: int) -> list[list[list[float]]]:
    """Stretches of the network (lon, lat) for the PDF's sketch; no external base map."""
    rows = db.execute(
        text("""
        SELECT ST_AsGeoJSON(geom) FROM pipes WHERE network_id = :r AND geom IS NOT NULL
    """),
        {"r": network_id},
    ).fetchall()
    lines = []
    for (g,) in rows:
        gj = json.loads(g)
        if gj["type"] == "LineString":
            lines.append(gj["coordinates"])
        elif gj["type"] == "MultiLineString":
            lines.extend(gj["coordinates"])
    return lines
