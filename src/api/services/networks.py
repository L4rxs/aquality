# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Queries and registration of networks (table `networks`). The caller passes the session."""

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core.errors import DomainError


def id_by_code(db: Session, code: str) -> int:
    """Id of the network with that code; ``ValueError`` if it does not exist."""
    mid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": code}).scalar()
    if mid is None:
        raise ValueError(f"Red '{code}' no encontrado en la base de datos.")
    return int(mid)


def exists(db: Session, network_id: int) -> bool:
    """Whether the network exists and is visible to the user (RLS)."""
    return db.execute(text("SELECT 1 FROM networks WHERE id = :r"), {"r": network_id}).first() is not None


def list_active(db: Session) -> list[dict[str, Any]]:
    """Lists every active network with counts and geographic extent.

    Includes the totals of nodes and pipes (active only) and bbox/centre computed from the
    nodes, so the frontend draws and centres new networks without hard-coded coordinates.
    bbox/centre are None if the network has no nodes yet. ``version_teselas`` changes on each
    import and goes in the URL of the network's tiles (F27 step 0A).
    """
    query = text("""
        SELECT m.id, m.code, m.name, m.department, m.population,
               m.is_active, m.is_demo,
            m.tiles_version,
            (SELECT COUNT(*) FROM nodes n
             WHERE n.network_id = m.id AND n.is_active = true) AS total_nodes,
            (SELECT COUNT(*) FROM pipes t
             WHERE t.network_id = m.id AND t.is_active = true) AS total_pipes,
            e.xmin, e.ymin, e.xmax, e.ymax
        FROM networks m
        LEFT JOIN LATERAL (
            SELECT ST_XMin(ST_Extent(n.geom)) AS xmin,
                   ST_YMin(ST_Extent(n.geom)) AS ymin,
                   ST_XMax(ST_Extent(n.geom)) AS xmax,
                   ST_YMax(ST_Extent(n.geom)) AS ymax
            FROM nodes n
            WHERE n.network_id = m.id AND n.is_active = true
        ) e ON true
        WHERE m.is_active = true
        ORDER BY m.name;
    """)
    rows = db.execute(query).mappings().all()
    out = []
    for r in rows:
        d = dict(r)
        if d.get("xmin") is None:
            d["bbox"] = None
            d["center"] = None
        else:
            d["bbox"] = [float(d.pop("xmin")), float(d.pop("ymin")), float(d.pop("xmax")), float(d.pop("ymax"))]
            d["center"] = [(d["bbox"][0] + d["bbox"][2]) / 2, (d["bbox"][1] + d["bbox"][3]) / 2]
            d.pop("ymin", None)
            d.pop("xmax", None)
            d.pop("ymax", None)
        out.append(d)
    return out


def get_by_id(db: Session, network_id: int) -> dict[str, Any] | None:
    """Returns one network by its ID."""
    query = text("SELECT * FROM networks WHERE id = :id;")
    result = db.execute(query, {"id": network_id}).mappings().first()
    return dict(result) if result else None


def create(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    """Creates a network in the context's organization and commits.

    409 if the visible name already exists in the organization (D-F11-4) or the technical code
    already exists in the platform.
    """
    from api.services.network_registration import free_name

    free_name(db, str(data.get("name") or ""))
    is_taken = db.execute(text("SELECT 1 FROM aq_taken_network_codes(:c) c WHERE c = :c"), {"c": data.get("code")})
    if is_taken.first() is not None:
        raise DomainError(409, f"El código de red «{data.get('code')}» ya está en uso")
    query = text("""
        INSERT INTO networks (code, name, department, population, is_active)
        VALUES (:code, :name, :department, :population, :is_active)
        RETURNING *;
    """)
    params = {
        "code": data.get("code"),
        "name": data.get("name"),
        "department": data.get("department"),
        "population": data.get("population"),
        "is_active": data.get("is_active", True),
    }
    try:
        result = db.execute(query, params).mappings().first()
    except IntegrityError as exc:  # race with another registration of the same name or code
        db.rollback()
        raise DomainError(409, "Ya existe una red con ese nombre o código") from exc
    db.commit()
    return dict(result) if result else {}


def sectors_geojson(db: Session, network_id: int) -> dict[str, Any]:
    """Active sectors of the network as a ``FeatureCollection`` (F24a).

    Geometry simplified to ~1 m and rounded to 6 decimals: it is for drawing the outline, not
    for measuring. Properties: ``codigo``, ``nombre`` and ``nodos``.
    """
    rows = db.execute(
        text("""
        SELECT code, name, nodes,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.00001), 6) AS geometry
          FROM hydraulic_sectors
         WHERE network_id = :r AND is_active = true AND geom IS NOT NULL
         ORDER BY name
    """),
        {"r": network_id},
    ).mappings()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(f["geometry"]),
                "properties": {"code": f["code"], "name": f["name"], "nodes": f["nodes"]},
            }
            for f in rows
        ],
    }
