# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Field visit plans prepared from the office (F12).

There is no offline app (PLAN_MAESTRO §1.2): the office chooses what to measure and where, the
crew does it and the reading is recorded in /campo against the plan.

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

from api.core.column_lists import columns
from api.core.errors import DomainError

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
        raise PlanError("fecha_visita debe incluir zona horaria")
    return date.astimezone(TZ).hour


def public_base_url() -> str:
    """Public origin of the frontend (in production, Caddy's own domain)."""
    base = os.getenv("PUBLIC_URL") or os.getenv("PUBLIC_API_URL") or "http://localhost:3000"
    return base.rstrip("/")


def link_url(token: str) -> str:
    # The token goes in the fragment: the browser does not send it to the server and it does not end up in the logs of
    # Caddy or the API.
    return f"{public_base_url()}/visita#t={token}"


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ─────────────────────────────── Network and nodes ──────────────────────────


def network(db: Session, network_id: int) -> dict:
    r = (
        db.execute(
            text(
                "SELECT id, code AS codigo, name AS nombre, population AS poblacion, is_demo AS es_demostracion FROM networks WHERE id = :r"
            ),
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
        SELECT n.id, n.type AS tipo, ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon, c.level AS nivel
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
        SELECT c.node_id AS nodo_id, c.level AS nivel, c.estimated_min_pressure AS presion_min_estimada,
               c.estimated_max_pressure AS presion_max_estimada, c.reference_hour AS hora_referencia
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
        [x for x in rows if x["presion_min_estimada"] is not None and x["presion_max_estimada"] is not None],
        key=lambda x: float(x["presion_max_estimada"]) - float(x["presion_min_estimada"]),
        reverse=True,
    )
    max_width = (
        float(with_band[0]["presion_max_estimada"]) - float(with_band[0]["presion_min_estimada"]) if with_band else 0.0
    )
    position_name = {x["nodo_id"]: i + 1 for i, x in enumerate(with_band)}
    for x in rows:
        level = int(x["nivel"])
        if level > 1:
            continue
        c = cand.setdefault(x["nodo_id"], {"motivos": [], "puntaje": 0.0})
        c["puntaje"] += 3.0 if level == 0 else 2.0
        if x["nodo_id"] in position_name:
            width = float(x["presion_max_estimada"]) - float(x["presion_min_estimada"])
            c["puntaje"] += 3.0 * (width / max_width if max_width > 0 else 0.0)
            hour = f" a las {int(x['hora_referencia']):02d}:00" if x["hora_referencia"] is not None else ""
            c["motivos"].append(
                {
                    "tipo": "confianza",
                    "texto": (
                        f"{LEVEL_TEXT[level]} y banda Monte Carlo de {_mwc(width)} "
                        f"(p05 {_mwc(x['presion_min_estimada'])} – p95 {_mwc(x['presion_max_estimada'])}{hour}); "
                        f"puesto {position_name[x['nodo_id']]} de {len(with_band)} por ancho de banda en la red."
                    ),
                    "nivel": level,
                    "ancho_banda_mca": round(width, 3),
                }
            )
        else:
            c["motivos"].append(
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
        SELECT f.element_id AS elemento_id, f.severity AS severidad, f.message AS mensaje,
               f.rule_code AS regla_codigo, u.id AS run_id, u.public_id AS id_visible, u.name AS nombre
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
        c = cand.setdefault(x["elemento_id"], {"motivos": [], "puntaje": 0.0})
        c["puntaje"] += 4.0 if x["severidad"] == "incumple" else 2.0
        mark = "■ Incumple" if x["severidad"] == "incumple" else "▲ Advertencia"
        c["motivos"].append(
            {
                "tipo": "auditoria",
                "severidad": x["severidad"],
                "texto": f"Auditoría «{x['nombre']}» ({x['id_visible'] or x['run_id']}): {mark}. {x['mensaje']}",
            }
        )


def _alert_reasons(db: Session, network_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT id, type AS tipo, node_id AS nodo_id, description AS descripcion, detail AS detalle, origin AS origen,
               created_at
          FROM alerts
         WHERE network_id = :r AND is_active = TRUE
           AND COALESCE(origin, 'simulacion') IN ('simulacion', 'telemetria', 'ia_telemetria')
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
        det = a["detalle"] if isinstance(a["detalle"], dict) else (json.loads(a["detalle"]) if a["detalle"] else {})
        nodes = []
        if a["nodo_id"]:
            nodes.append((a["nodo_id"], None))
        for p in det.get("peores") or []:
            nodes.append((p.get("nodo_id"), p.get("presion_mca")))
        source = "telemetría" if (a["origen"] or "").find("telemetria") >= 0 else "simulación"
        # F24d (D-M2b-2): name for people, never the internal code
        name = alert_type_name(a["tipo"])
        kind = name[:1].lower() + name[1:]
        for nid, p in nodes:
            if nid not in valid:
                continue
            c = cand.setdefault(nid, {"motivos": [], "puntaje": 0.0})
            c["puntaje"] += 3.0
            value = f" ({_mwc(p)})" if p is not None else ""
            c["motivos"].append(
                {
                    "tipo": "alerta",
                    "alerta_id": a["id"],
                    "tipo_alerta": a["tipo"],
                    "origen_alerta": source,
                    "texto": f"Alerta vigente de {kind} por {source} #{a['id']}: entre los peores nodos{value}.",
                }
            )


def _shutdown_reasons(db: Session, network_id: int, cand: dict[str, dict]) -> None:
    rows = (
        db.execute(
            text("""
        SELECT id, created_at AS creado_en, result AS resultado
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
        res = t["resultado"] if isinstance(t["resultado"], dict) else json.loads(t["resultado"])
        if res.get("estado") != "completado":
            continue
        date = t["creado_en"].astimezone(TZ).strftime("%d-%m-%Y")
        stretch = res.get("tuberia_id")
        if stretch in seen:
            continue
        seen.add(stretch)
        for n in res.get("nodos") or []:
            if n.get("estado") not in SHUTDOWN_AFFECTED or n.get("id") not in valid:
                continue
            c = cand.setdefault(n["id"], {"motivos": [], "puntaje": 0.0})
            c["puntaje"] += 2.0
            c["motivos"].append(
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

    The one that stays keeps its score and lists in ``cercanos`` the grouped nodes with their
    distance, so the crew knows that measurement also covers them. Without coordinates nothing is
    grouped.
    """
    chosen_items: list[dict] = []
    grouped_items = 0
    for s in items:
        s.setdefault("cercanos", [])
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
                e["cercanos"].append({"nodo_id": s["nodo_id"], "distancia_m": round(d, 1)})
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
                "nodo_id": nid,
                "puntaje": round(c["puntaje"], 3),
                "motivos": group_reasons(c["motivos"]),
                "nivel": info[nid]["nivel"],
                "lat": _f(info[nid]["lat"]),
                "lon": _f(info[nid]["lon"]),
            }
        )
    items.sort(key=lambda x: (-x["puntaje"], x["nodo_id"]))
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
        "red_id": network_id,
        "candidatos": len(items),
        "sugerencias": items[:limit],
        "nodos_con_banda": int(band),
        "agrupados": grouped_items,
        "criterio": (
            "Confianza N0/N1 y ancho de la banda Monte Carlo, hallazgos de auditoría sobre la red "
            "(sin dictámenes anulados ni corridas sobre otra versión del modelo), "
            "alertas vigentes y nodos afectados en cierres de los últimos "
            f"{SHUTDOWN_WINDOW_DAYS} días. Ordenado por la suma de esa evidencia; los nodos a menos de "
            f"{GROUPING_RADIUS_M:.0f} m de uno con más evidencia se agrupan en él (un solo punto en campo)."
        ),
    }


# ─────────────────────────────── Planes ─────────────────────────────────────


def _plan(db: Session, plan_id: int) -> dict:
    p = (
        db.execute(text(f"SELECT {columns('visit_plans')} FROM visit_plans WHERE id = :p"), {"p": plan_id})
        .mappings()
        .first()
    )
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
    if p["estado"] != "abierto":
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
    info = _valid_nodes(db, plan["red_id"], nodes)
    missing = [n for n in nodes if n not in info]
    if missing:
        raise PlanError(f"Nodos que no existen o no están activos en la red: {', '.join(missing[:10])}", 404)
    not_junction = [n for n in nodes if info[n]["tipo"] != "junction"]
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
            VALUES (:p, :r, :n, :o, :origen, CAST(:m AS JSONB), :a, :i, :nivel)
            ON CONFLICT (plan_id, node_id) DO NOTHING
            RETURNING id
        """),
            {
                "p": plan["id"],
                "r": plan["red_id"],
                "n": n,
                "o": order,
                "origen": source.get(n, "manual"),
                "m": json.dumps(reasons.get(n, []), ensure_ascii=False),
                "a": (access or {}).get(n),
                "i": (instrument or {}).get(n) or DEFAULT_INSTRUMENT,
                "nivel": info[n]["nivel"],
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
    by_node = {s["nodo_id"]: s["motivos"] for s in suggestion["sugerencias"]}
    if nodes is None:
        chosen_items = [s["nodo_id"] for s in suggestion["sugerencias"][:limit]]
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
        VALUES (:r, :n, :f, :notas, :h, CAST(:c AS JSONB), :u) RETURNING id
    """),
        {
            "r": network_id,
            "n": name.strip(),
            "f": visit_date,
            "notas": notes,
            "h": hour,
            "c": json.dumps(levels_summary(db, network_id)),
            "u": user_id,
        },
    ).scalar()
    _insert_points(db, {"id": plan_id, "red_id": network_id}, chosen_items, by_node, source)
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
        resimulate = hour != p["simulacion_hora"]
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
    suggestion = {s["nodo_id"]: s["motivos"] for s in suggest(db, p["red_id"], limit=MAX_POINTS)["sugerencias"]}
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
        text("SELECT node_id AS nodo_id FROM visit_plan_points WHERE id = :i AND plan_id = :p"),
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
        SELECT p.id, p.name AS nombre, p.visit_date AS fecha_visita, p.status AS estado,
               p.simulation_status AS simulacion_estado, p.created_at AS creado_en, p.closed_at AS cerrado_en,
               u.username AS creado_por,
               (SELECT COUNT(*) FROM visit_plan_points x WHERE x.plan_id = p.id) AS puntos,
               (SELECT COUNT(DISTINCT m.node_id) FROM field_measurements m
                  JOIN visit_plan_points x ON x.plan_id = p.id AND x.node_id = m.node_id
                 WHERE m.visit_plan_id = p.id) AS cubiertos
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
            "nombre": r["nombre"],
            "fecha_visita": r["fecha_visita"].isoformat(),
            "estado": r["estado"],
            "simulacion_estado": r["simulacion_estado"],
            "creado_en": r["creado_en"].isoformat(),
            "cerrado_en": r["cerrado_en"].isoformat() if r["cerrado_en"] else None,
            "creado_por": r["creado_por"],
            "puntos": int(r["puntos"]),
            "cubiertos": int(r["cubiertos"]),
        }
        for r in rows
    ]


def active_model_sha(network_code: str) -> str | None:
    from api.services.audit.opinion import file_sha256
    from api.tasks.scenarios import _get_base_inp_path

    path = _get_base_inp_path(network_code)
    return file_sha256(path) if path and os.path.exists(path) else None


def _simulation_status(p: dict, current_sha: str | None) -> dict:
    hour = p["simulacion_hora"]
    base = {
        "estado": p["simulacion_estado"],
        "hora": hour,
        "modelo_sha256": p["simulacion_modelo_sha256"],
        "calculada_en": p["simulacion_en"].isoformat() if p["simulacion_en"] else None,
        "supuestos": p["simulacion_supuestos"],
        "vigente": False,
        "motivo": None,
    }
    if p["simulacion_estado"] == "lista":
        if current_sha and p["simulacion_modelo_sha256"] != current_sha:
            base["motivo"] = f"{NO_SIMULATION}: el modelo activo cambió después de simular el plan; vuelva a simular."
        else:
            base["vigente"] = True
    elif p["simulacion_estado"] in ("pendiente", "ejecutando"):
        base["motivo"] = f"{NO_SIMULATION}: la simulación del plan a las {hour:02d}:00 está en curso."
    else:
        base["motivo"] = f"{NO_SIMULATION}: {p['simulacion_error'] or 'la simulación del plan falló'}."
    return base


def _readings(db: Session, plan_id: int) -> dict[str, dict]:
    rows = (
        db.execute(
            text("""
        SELECT DISTINCT ON (m.node_id) m.node_id AS nodo_id, m.id, m.measured_at AS fecha_hora,
               m.pressure_mwc AS presion_mca, m.simulated_pressure_mwc AS presion_simulada_mca,
               m.delta_mwc AS delta_mca, m.instrument_code AS instrumento_codigo, m.capture_type AS tipo_captura,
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
        r["nodo_id"]: {
            "medicion_id": r["id"],
            "fecha_hora": r["fecha_hora"].isoformat(),
            "presion_mca": _f(r["presion_mca"]),
            "presion_simulada_mca": _f(r["presion_simulada_mca"]),
            "delta_mca": _f(r["delta_mca"]),
            "instrumento_codigo": r["instrumento_codigo"],
            "tipo_captura": r["tipo_captura"],
            "operario": r["username"],
            "lecturas": int(r["n"]),
        }
        for r in rows
    }


# F24d (D-M2b-1, D-M2b-2): name for people of each alert type (the same as
# frontend/aquality-web/src/hooks/useAlertasActivas.ts, NOMBRE_TIPO); never the internal code.
ALERT_TYPE_NAME = {
    "presion_baja": "Presión baja",
    "presion_alta": "Presión alta",
    "rotura_probable": "Rotura probable",
    "demanda_anomala": "Demanda anómala",
    "patron_atipico": "Patrón atípico",
    "cloro_bajo": "Cloro bajo",
    "sin_servicio": "Sin servicio",
    "desviacion_telemetria": "Desviación entre telemetría y modelo",
}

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
        if n == 1:
            ids = f" {_ids_txt(m['alerta_ids'])}" if m["alerta_ids"] else ""
            text_value = (
                f"{m['nombre']}: alerta vigente por {m['origen_alerta']}{ids}; el nodo está entre los peores{value}."
            )
        else:
            text_value = (
                f"{m['nombre']} × {n}: alertas vigentes por {m['origen_alerta']} ({_ids_txt(m['alerta_ids'])}); "
                f"el nodo está entre los peores{value}."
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
            text(f"""
        SELECT {columns("visit_plan_points", "x")}, ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon, c.level AS nivel_actual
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
        has_it = current and x["presion_esperada_mca"] is not None
        reasons = point_reasons(
            x["motivos"],
            _f(x["banda_min_mca"]) if has_it else None,
            _f(x["banda_max_mca"]) if has_it else None,
            plan.get("simulacion_hora"),
        )
        out.append(
            {
                "id": x["id"],
                "numero": i,
                "nodo_id": x["nodo_id"],
                "origen": x["origen"],
                "motivos": reasons,
                "acceso": x["acceso"],
                "instrumento": x["instrumento"],
                "lat": _f(x["lat"]),
                "lon": _f(x["lon"]),
                "presion_esperada_mca": _f(x["presion_esperada_mca"]) if has_it else None,
                "banda_min_mca": _f(x["banda_min_mca"]) if has_it else None,
                "banda_max_mca": _f(x["banda_max_mca"]) if has_it else None,
                "sin_simulacion": None
                if has_it
                else (reason or f"{NO_SIMULATION}: el nodo no tiene resultado a esa hora."),
                "nivel_inicial": x["nivel_inicial"],
                "nivel_actual": x["nivel_actual"],
            }
        )
    return out


def plan_detail(db: Session, plan_id: int) -> dict:
    p = _plan(db, plan_id)
    r = network(db, p["red_id"])
    sim = _simulation_status(p, active_model_sha(r["codigo"]))
    pts = plan_points(db, p, sim["vigente"], sim["motivo"])
    lect = _readings(db, plan_id)
    for x in pts:
        x["lectura"] = lect.get(x["nodo_id"])
    covered = [x for x in pts if x["lectura"]]
    links = (
        db.execute(
            text("""
        SELECT e.id, e.created_at AS creado_en, e.expires_at AS vence_en, e.revoked_at AS revocado_en,
               e.last_used_at AS ultimo_uso_en, e.use_count AS usos, u.username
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
            {"ids": [i for i in (p["creado_por"], p["cerrado_por"]) if i]},
        ).fetchall()
    }
    return {
        "id": p["id"],
        "nombre": p["nombre"],
        "notas": p["notas"],
        "estado": p["estado"],
        "red": {
            "id": r["id"],
            "codigo": r["codigo"],
            "nombre": r["nombre"],
            "es_demostracion": bool(r.get("es_demostracion")),
        },
        "fecha_visita": p["fecha_visita"].isoformat(),
        "hora_local": p["simulacion_hora"],
        "creado_por": users.get(p["creado_por"]),
        "creado_en": p["creado_en"].isoformat(),
        "cerrado_por": users.get(p["cerrado_por"]),
        "cerrado_en": p["cerrado_en"].isoformat() if p["cerrado_en"] else None,
        "simulacion": sim,
        "puntos": pts,
        "cobertura": {"total": len(pts), "cubiertos": len(covered), "pendientes": len(pts) - len(covered)},
        "confianza_inicial": p["confianza_inicial"],
        "resumen_cierre": p["resumen_cierre"],
        "enlaces": [
            {
                "id": e["id"],
                "creado_en": e["creado_en"].isoformat(),
                "vence_en": e["vence_en"].isoformat(),
                "revocado_en": e["revocado_en"].isoformat() if e["revocado_en"] else None,
                "ultimo_uso_en": e["ultimo_uso_en"].isoformat() if e["ultimo_uso_en"] else None,
                "usos": e["usos"],
                "creado_por": e["username"],
                "vigente": e["revocado_en"] is None and e["vence_en"] > now,
            }
            for e in links
        ],
    }


# ─────────────────────────────── Simulation ─────────────────────────────────


def simulate(db: Session, plan_id: int, inp_path: str, sha: str) -> dict:
    """Simulates the model at the plan's local time and stores pressure and band per point."""
    from api.services.confidence import compute_montecarlo_band

    p = _plan(db, plan_id)
    hour = int(p["simulacion_hora"])
    levels: dict[Any, Any] = {
        row[0]: row[1]
        for row in db.execute(
            text("SELECT node_id AS nodo_id, level AS nivel FROM node_confidence WHERE network_id = :r"),
            {"r": p["red_id"]},
        ).fetchall()
    }
    # F24d (D-M2b-4): no open transaction while it simulates, and within the task's limit (180 s)
    db.commit()
    res = compute_montecarlo_band(inp_path, levels, target_hour=hour, budget_s=120)
    # The plan is locked before its points, in the same order as a cascading delete: the other way round, deleting the
    # plan while the simulation finishes ends in a deadlock (S0)
    db.execute(text("SELECT 1 FROM visit_plans WHERE id = :p FOR UPDATE"), {"p": plan_id})
    points = [
        r[0]
        for r in db.execute(text("SELECT node_id AS nodo_id FROM visit_plan_points WHERE plan_id = :p"), {"p": plan_id})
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
    return {"id": eid, "token": token, "url": link_url(token), "vence_en": expires_at.isoformat()}


def reprintable_link(db: Session, plan_id: int) -> dict | None:
    """
    The plan's most recent current link that the server can write again (it has a seed and its
    token matches the current SECRET_KEY), or None. Links from before F10a have no seed.
    """
    rows = (
        db.execute(
            text("""
        SELECT id, token_sha256, token_seed AS token_semilla, expires_at AS vence_en FROM visit_plan_links
         WHERE plan_id = :p AND revoked_at IS NULL AND expires_at > NOW() AND token_seed IS NOT NULL
         ORDER BY created_at DESC, id DESC
    """),
            {"p": plan_id},
        )
        .mappings()
        .all()
    )
    for f in rows:
        token = token_from_seed(f["token_semilla"])
        if hmac.compare_digest(hash_token(token), f["token_sha256"].strip()):
            return {"id": f["id"], "token": token, "url": link_url(token), "vence_en": f["vence_en"].isoformat()}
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
    new link with `revocados` (ids). It does not commit the transaction.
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
    return {**new_item, "revocados": sorted(revoked_count)}


def link_from_token(db: Session, plan_id: int, token: str) -> dict | None:
    e = (
        db.execute(
            text("""
        SELECT id, expires_at AS vence_en FROM visit_plan_links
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
         RETURNING id, plan_id, expires_at AS vence_en, organization_id AS organizacion_id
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
    d = plan_detail(db, plan_id)
    return {
        "nombre": d["nombre"],
        "red": d["red"]["nombre"],
        "fecha_visita": d["fecha_visita"],
        "hora_local": d["hora_local"],
        "notas": d["notas"],
        "estado": d["estado"],
        "simulacion": {
            "vigente": d["simulacion"]["vigente"],
            "motivo": d["simulacion"]["motivo"],
            "hora": d["simulacion"]["hora"],
        },
        "enlace_vence_en": expires_at.isoformat(),
        "puntos": [
            {
                "numero": x["numero"],
                "nodo_id": x["nodo_id"],
                "lat": x["lat"],
                "lon": x["lon"],
                "acceso": x["acceso"],
                "instrumento": x["instrumento"],
                "presion_esperada_mca": x["presion_esperada_mca"],
                "banda_min_mca": x["banda_min_mca"],
                "banda_max_mca": x["banda_max_mca"],
                "sin_simulacion": x["sin_simulacion"],
                "motivos": [m.get("texto") for m in (x["motivos"] or [])],
            }
            for x in d["puntos"]
        ],
    }


# ─────────────────────────────── Readings and closing ───────────────────────


def validate_reading(db: Session, plan_id: int, network_id: int, node_id: str) -> None:
    p = db.execute(
        text("SELECT network_id AS red_id, status AS estado FROM visit_plans WHERE id = :p"), {"p": plan_id}
    ).fetchone()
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
    recompute_levels(db, p["red_id"])
    d = plan_detail(db, plan_id)
    pending = [x["nodo_id"] for x in d["puntos"] if not x["lectura"]]
    if pending and not confirm_pending:
        raise PlanError(
            f"Quedan {len(pending)} puntos sin lectura ({', '.join(pending[:10])}). "
            "Confirme que cierra el plan con pendientes.",
            409,
        )
    deltas = [x["lectura"]["delta_mca"] for x in d["puntos"] if x["lectura"] and x["lectura"]["delta_mca"] is not None]
    by_point = [
        {
            "nodo_id": x["nodo_id"],
            "nivel_inicial": x["nivel_inicial"],
            "nivel_final": x["nivel_actual"],
            "cubierto": x["lectura"] is not None,
            "comparada": bool(x["lectura"] and x["lectura"]["delta_mca"] is not None),
            "delta_mca": x["lectura"]["delta_mca"] if x["lectura"] else None,
        }
        for x in d["puntos"]
    ]
    final = levels_summary(db, p["red_id"])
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
        "red_antes": (p["confianza_inicial"] or {}).get("conteo"),
        "red_despues": final["conteo"],
        "porcentaje_n3_antes": (p["confianza_inicial"] or {}).get("porcentaje_validado_campo"),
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
