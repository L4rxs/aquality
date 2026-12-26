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
        raise DomainError(400, "levels debe ser una lista de enteros 0-3") from exc
    if any(n < 0 or n > 3 for n in items):
        raise DomainError(400, "levels debe estar entre 0 y 3")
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
            n.id, n.network_id, n.type, n.elevation, n.base_demand,
            ST_X(ST_Centroid(n.geom)) as longitude,
            ST_Y(ST_Centroid(n.geom)) as latitude,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.name as network,
            c.level, c.confidence_level, c.estimated_min_pressure,
            c.estimated_max_pressure,
            c.reference_pressure, c.reference_hour,
            c.last_validation, c.delta_mwc,
            c.updated_at AS confidence_updated_at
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
        query += " AND COALESCE(c.level, 0) = ANY(:levels)"
        params["levels"] = confidence_levels(levels)
    if after_id is not None:
        query += " AND n.id > :despues"
        params["despues"] = after_id
    query += " ORDER BY n.id LIMIT :limit OFFSET :offset"

    features = []
    for row in db.execute(text(query), params).fetchall():
        computed = row.level is not None
        features.append(
            {
                "type": "Feature",
                "geometry": row.geometry if row.geometry else None,
                "properties": {
                    "id": row.id,
                    "network_id": row.network_id,
                    "type": row.type,
                    "elevation": _num(row.elevation),
                    "base_demand": _num(row.base_demand),
                    "longitude": _num(row.longitude),
                    "latitude": _num(row.latitude),
                    "network": row.network,
                    "level": int(row.level) if computed else 0,
                    "confidence_level": row.confidence_level if computed else "topologia",
                    "confidence_computed": computed,
                    "estimated_min_pressure": _num(row.estimated_min_pressure),
                    "estimated_max_pressure": _num(row.estimated_max_pressure),
                    "reference_pressure": _num(row.reference_pressure),
                    "reference_hour": row.reference_hour,
                    "last_validation": row.last_validation.isoformat() if row.last_validation else None,
                    "delta_mwc": _num(row.delta_mwc),
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "features": features,
        "count": len(features),
        "next": _next([str(f["properties"]["id"]) for f in features], limit),  # type: ignore[index]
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
        SELECT timestamp, pressure, demand
        FROM simulation_results
        WHERE network_id = :m AND node_id = :n AND timestamp > :since AND timestamp <= :until
        ORDER BY timestamp
    """),
            {"m": network_id, "n": node_id, "since": latest - timedelta(hours=hours), "until": latest},
        ).fetchall()
        if latest is not None
        else []
    )
    return {
        "node_id": node_id,
        "network_id": network_id,
        "source": "resultados_simulacion",
        "points": [
            {"timestamp": r.timestamp.isoformat(), "pressure_mwc": _num(r.pressure), "demand_lps": _num(r.demand)}
            for r in rows
        ],
    }


def node(db: Session, node_id: str) -> dict[str, Any]:
    """Detail of an active node with its latest simulated pressure; 404 if it does not exist."""
    row = db.execute(
        text("""
        SELECT
            n.id, n.type, n.elevation, n.base_demand,
            ST_AsGeoJSON(n.geom)::json as geometry,
            m.name as network,
            rs.pressure as ultima_presion,
            rs.timestamp as last_reading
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
        "type": row.type,
        "elevation": float(row.elevation) if row.elevation else None,
        "base_demand": float(row.base_demand) if row.base_demand else 0,
        "geometry": row.geometry,
        "network": row.network,
        "last_pressure": float(row.ultima_presion) if row.ultima_presion else None,
        "last_reading": row.last_reading.isoformat() if row.last_reading else None,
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
            t.start_node as start_node_id,
            t.end_node as end_node_id,
            t.diameter_mm,
            t.length_m,
            t.material,
            t.roughness,
            t.type,
            t.network_id,
            m.code as network_code,
            ST_AsGeoJSON(t.geom)::json as geometry,
            ni.id as start_node_name,
            nf.id as end_node_name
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
    statuses = initial_link_statuses(db, {r.network_code for r in rows if r.type in ("valve", "pump")})
    features = [
        {
            "type": "Feature",
            "geometry": row.geometry,
            "properties": {
                "id": row.id,
                "start_node_id": row.start_node_id,
                "end_node_id": row.end_node_id,
                "diameter_mm": float(row.diameter_mm) if row.diameter_mm else None,
                "length_m": float(row.length_m) if row.length_m else None,
                "material": row.material,
                "roughness": float(row.roughness) if row.roughness else None,
                "start_node_name": row.start_node_name,
                "end_node_name": row.end_node_name,
                "type": row.type,
                "network_id": row.network_id,
                "initial_status": statuses.get((row.network_code, row.id)),
            },
        }
        for row in rows
    ]
    return {
        "type": "FeatureCollection",
        "features": features,
        "count": len(features),
        "next": _next([str(r.id) for r in rows], limit),
    }


def statistics(db: Session) -> dict[str, Any]:
    """Counters of the full network, without GeoJSON."""
    latest = db.execute(text("SELECT MAX(timestamp) FROM simulation_results")).scalar()
    return {
        "total_nodes": db.execute(text("SELECT COUNT(*) FROM nodes WHERE is_active = true")).scalar(),
        "total_pipes": db.execute(text("SELECT COUNT(*) FROM pipes WHERE is_active = true")).scalar(),
        "active_networks": db.execute(
            text("SELECT COUNT(DISTINCT network_id) FROM nodes WHERE is_active = true")
        ).scalar(),
        "last_simulation": latest.isoformat() if latest else None,
        "status": "operativa",
    }


def model_for_download(db: Session, network_id: int) -> tuple[Path, str]:
    """Path of the active ``.inp``, checked with WNTR, and its SHA-256."""
    code = db.execute(text("SELECT code FROM networks WHERE id = :mid"), {"mid": network_id}).scalar()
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
