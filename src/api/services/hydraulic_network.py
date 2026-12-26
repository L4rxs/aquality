# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Queries of the hydraulic network: nodes, pipes, series and active model (F10a).

It used to live in the network router. Here are the GeoJSON queries (with each node's N0–N3
confidence), a node's simulated series, the real initial status of valves and pumps read
from the active ``.inp`` (the database does not store it and it is never made up) and the
path of the model to download it.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

import wntr
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError

logger = logging.getLogger(__name__)

# Root of the repository (or /app in the image): src/api/services/ → three levels up
ROOT = Path(__file__).resolve().parent.parent.parent.parent
LINK_TYPES = {"pipe", "valve", "pump"}


def _num(v: Any) -> float | None:
    """NUMERIC → float keeping 0.0 (`if v` used to turn 0 into None)."""
    return float(v) if v is not None else None


def model_path(db: Session, network_code: str) -> Path:
    """Local path of the network's active model (F11: ``ModelStore``; the network is identified by its code)."""
    from api.services.model_versions import active_path_in

    return active_path_in(db, network_code)


def require_network(db: Session, network_id: int, message: str = "Red no encontrada") -> None:
    """404 with ``message`` if the network does not exist."""
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": network_id}).first():
        raise DomainError(404, message)


def confidence_levels(levels: str) -> list[int]:
    """List "0,1,2" → [0, 1, 2]; 400 if they are not integers between 0 and 3."""
    try:
        items = sorted({int(x) for x in levels.split(",") if x.strip()})
    except ValueError as exc:
        raise DomainError(400, "niveles debe ser una lista de enteros 0-3") from exc
    if any(n < 0 or n > 3 for n in items):
        raise DomainError(400, "niveles debe estar entre 0 y 3")
    return items


MAX_PAGE_SIZE = 10000


def _next(ids: list[str], limit: int) -> str | None:
    """Cursor of the next page (``None`` if this was the last one)."""
    return ids[-1] if len(ids) == limit and ids else None


def nodes(
    db: Session, network_id: int | None, levels: str | None, limit: int, offset: int, after_id: str | None = None
) -> dict[str, Any]:
    """Active nodes in GeoJSON with their hydraulic confidence (week 2), paginated by cursor (F25)."""
    query = """
        SELECT
            n.id, n.network_id AS red_id, n.type AS tipo, n.elevation AS elevacion, n.base_demand AS demanda_base,
            ST_X(ST_Centroid(n.geom)) as longitud,
            ST_Y(ST_Centroid(n.geom)) as latitud,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.name as red,
            c.level AS nivel, c.confidence_level AS nivel_confianza, c.estimated_min_pressure AS presion_min_estimada,
            c.estimated_max_pressure AS presion_max_estimada,
            c.reference_pressure AS presion_referencia, c.reference_hour AS hora_referencia,
            c.last_validation AS ultima_validacion, c.delta_mwc AS delta_mca,
            c.updated_at AS confianza_actualizada
        FROM nodes n
        LEFT JOIN networks m ON n.network_id = m.id
        LEFT JOIN node_confidence c ON c.network_id = n.network_id AND c.node_id = n.id
        WHERE n.is_active = true
    """
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if network_id:
        query += " AND n.network_id = :mid"
        params["mid"] = network_id
    if levels:
        query += " AND COALESCE(c.level, 0) = ANY(:niveles)"
        params["niveles"] = confidence_levels(levels)
    if after_id is not None:
        query += " AND n.id > :despues"
        params["despues"] = after_id
    query += " ORDER BY n.id LIMIT :limit OFFSET :offset"

    features = []
    for row in db.execute(text(query), params).fetchall():
        computed = row.nivel is not None
        features.append(
            {
                "type": "Feature",
                "geometry": row.geometry if row.geometry else None,
                "properties": {
                    "id": row.id,
                    "red_id": row.red_id,
                    "tipo": row.tipo,
                    "elevacion": _num(row.elevacion),
                    "demanda_base": _num(row.demanda_base),
                    "longitud": _num(row.longitud),
                    "latitud": _num(row.latitud),
                    "red": row.red,
                    "nivel": int(row.nivel) if computed else 0,
                    "nivel_confianza": row.nivel_confianza if computed else "topologia",
                    "confianza_calculada": computed,
                    "presion_min_estimada": _num(row.presion_min_estimada),
                    "presion_max_estimada": _num(row.presion_max_estimada),
                    "presion_referencia": _num(row.presion_referencia),
                    "hora_referencia": row.hora_referencia,
                    "ultima_validacion": row.ultima_validacion.isoformat() if row.ultima_validacion else None,
                    "delta_mca": _num(row.delta_mca),
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "count": len(features),
        "siguiente": _next([str(f["properties"]["id"]) for f in features], limit),  # type: ignore[index]
    }


def node_series(db: Session, network_id: int, node_id: str, hours: int) -> dict[str, Any]:
    """Simulated hourly series of the node in the last ``hours`` up to the most recent simulation.

    Empty list if there are no simulations; gaps are never filled with estimated values.
    """
    if not db.execute(
        text("SELECT 1 FROM nodes WHERE network_id = :m AND id = :n"), {"m": network_id, "n": node_id}
    ).fetchone():
        raise DomainError(404, f"Nodo '{node_id}' no existe en la red {network_id}")
    # F8: first the last hour and then the range with fixed values, so the planner reads only the monthly partitions of
    # that range.
    latest = db.execute(
        text("SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :m AND node_id = :n"),
        {"m": network_id, "n": node_id},
    ).scalar()
    rows = (
        db.execute(
            text("""
        SELECT timestamp, pressure AS presion, demand AS demanda
        FROM simulation_results
        WHERE network_id = :m AND node_id = :n AND timestamp > :desde AND timestamp <= :hasta
        ORDER BY timestamp
    """),
            {"m": network_id, "n": node_id, "desde": latest - timedelta(hours=hours), "hasta": latest},
        ).fetchall()
        if latest is not None
        else []
    )
    return {
        "nodo_id": node_id,
        "red_id": network_id,
        "fuente": "resultados_simulacion",
        "puntos": [
            {"timestamp": r.timestamp.isoformat(), "presion_mca": _num(r.presion), "demanda_lps": _num(r.demanda)}
            for r in rows
        ],
    }


def node(db: Session, node_id: str) -> dict[str, Any]:
    """Detail of an active node with its latest simulated pressure; 404 if it does not exist."""
    row = db.execute(
        text("""
        SELECT
            n.id, n.type AS tipo, n.elevation AS elevacion, n.base_demand AS demanda_base,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.name as red,
            rs.pressure as ultima_presion,
            rs.timestamp as ultima_lectura
        FROM nodes n
        LEFT JOIN networks m ON n.network_id = m.id
        LEFT JOIN LATERAL (
            SELECT pressure, timestamp
            FROM simulation_results
            WHERE node_id = :nid
            ORDER BY timestamp DESC
            LIMIT 1
        ) rs ON true
        WHERE n.id = :nid AND n.is_active = true
    """),
        {"nid": node_id},
    ).fetchone()
    if not row:
        raise DomainError(404, f"Nodo {node_id} no encontrado o inactivo")
    return {
        "id": row.id,
        "tipo": row.tipo,
        "elevacion": float(row.elevacion) if row.elevacion else None,
        "demanda_base": float(row.demanda_base) if row.demanda_base else 0,
        "geometry": row.geometry,
        "red": row.red,
        "ultima_presion": float(row.ultima_presion) if row.ultima_presion else None,
        "ultima_lectura": row.ultima_lectura.isoformat() if row.ultima_lectura else None,
    }


def initial_link_statuses(db: Session, codes: set[str]) -> dict[tuple[str, str], str]:
    """{(network_code, link): 'open'|'closed'} of valves and pumps, read from the active ``.inp``."""
    from wntr.network import LinkStatus

    statuses: dict[tuple[str, str], str] = {}
    for code in codes:
        inp = model_path(db, code)
        if not inp.exists():
            continue
        try:
            wn = wntr.network.WaterNetworkModel(str(inp))
        except Exception as e:  # modelo corrupto: no inventar estados
            logger.warning("No se pudo leer %s para estados de enlaces: %s", inp, e, exc_info=True)
            continue
        for name in list(wn.valve_name_list) + list(wn.pump_name_list):
            st = wn.get_link(name).initial_status
            statuses[(code, name)] = "closed" if st == LinkStatus.Closed else "open"
    return statuses


def pipes(
    db: Session,
    network_id: int | None,
    material: str | None,
    kind: str | None,
    limit: int,
    after_id: str | None = None,
) -> dict[str, Any]:
    """Active links in GeoJSON, with the real initial status of valves and pumps; paginated by cursor (F25)."""
    query = """
        SELECT
            t.id,
            t.start_node as nodo_inicio_id,
            t.end_node as nodo_fin_id,
            t.diameter_mm AS diametro_mm,
            t.length_m AS longitud_m,
            t.material,
            t.roughness AS rugosidad,
            t.type AS tipo,
            t.network_id AS red_id,
            m.code as red_codigo,
            ST_AsGeoJSON(t.geom)::json as geometry,
            ni.id as nodo_inicio_nombre,
            nf.id as nodo_fin_nombre
        FROM pipes t
        JOIN networks m ON m.id = t.network_id
        LEFT JOIN nodes ni ON ni.network_id = t.network_id AND t.start_node = ni.id
        LEFT JOIN nodes nf ON nf.network_id = t.network_id AND t.end_node = nf.id
        WHERE t.is_active = true
    """
    params: dict[str, Any] = {"limit": limit}
    if network_id:
        query += " AND t.network_id = :mid"
        params["mid"] = network_id
    if material:
        query += " AND UPPER(t.material) LIKE UPPER(:mat)"
        params["mat"] = f"%{material}%"
    types = [x.strip().lower() for x in kind.split(",")] if kind else []
    if types:
        invalid = set(types) - LINK_TYPES
        if invalid:
            raise DomainError(400, f"Tipos inválidos: {sorted(invalid)}")
        query += " AND t.type = ANY(:tipos)"
        params["tipos"] = types
    if after_id is not None:
        query += " AND t.id > :despues"
        params["despues"] = after_id
    query += " ORDER BY t.id LIMIT :limit"

    rows = db.execute(text(query), params).fetchall()
    statuses = initial_link_statuses(db, {r.red_codigo for r in rows if r.tipo in ("valve", "pump")})
    features = [
        {
            "type": "Feature",
            "geometry": row.geometry,
            "properties": {
                "id": row.id,
                "nodo_inicio_id": row.nodo_inicio_id,
                "nodo_fin_id": row.nodo_fin_id,
                "diametro_mm": float(row.diametro_mm) if row.diametro_mm else None,
                "longitud_m": float(row.longitud_m) if row.longitud_m else None,
                "material": row.material,
                "rugosidad": float(row.rugosidad) if row.rugosidad else None,
                "nodo_inicio_nombre": row.nodo_inicio_nombre,
                "nodo_fin_nombre": row.nodo_fin_nombre,
                "tipo": row.tipo,
                "red_id": row.red_id,
                "estado_inicial": statuses.get((row.red_codigo, row.id)),
            },
        }
        for row in rows
    ]
    return {
        "type": "FeatureCollection",
        "features": features,
        "count": len(features),
        "siguiente": _next([str(r.id) for r in rows], limit),
    }


def statistics(db: Session) -> dict[str, Any]:
    """Counters of the full network, without GeoJSON."""
    latest = db.execute(text("SELECT MAX(timestamp) FROM simulation_results")).scalar()
    return {
        "total_nodos": db.execute(text("SELECT COUNT(*) FROM nodes WHERE is_active = true")).scalar(),
        "total_tuberias": db.execute(text("SELECT COUNT(*) FROM pipes WHERE is_active = true")).scalar(),
        "redes_activas": db.execute(
            text("SELECT COUNT(DISTINCT network_id) FROM nodes WHERE is_active = true")
        ).scalar(),
        "ultima_simulacion": latest.isoformat() if latest else None,
        "status": "operativa",
    }


def model_for_download(db: Session, network_id: int) -> tuple[Path, str]:
    """Path of the active ``.inp``, checked with WNTR, and its SHA-256."""
    code = db.execute(text("SELECT code AS codigo FROM networks WHERE id = :mid"), {"mid": network_id}).scalar()
    if not code:
        raise DomainError(404, "Red hidráulica no encontrada")
    path = model_path(db, code)
    if not path.exists():
        raise DomainError(404, f"Modelo INP no encontrado para la red '{code}'")
    try:
        wntr.network.WaterNetworkModel(str(path))
    except Exception as e:
        raise DomainError(500, f"Modelo INP corrupto o inválido: {str(e)}") from e
    return path, hashlib.sha256(path.read_bytes()).hexdigest()
