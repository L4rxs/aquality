# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Consultas y alta de redes (tabla `redes` hasta el renombre de F13). La sesión la pasa quien llama."""

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errores import ErrorDeDominio


def id_por_codigo(db: Session, codigo: str) -> int:
    """Id de la red con ese código; ``ValueError`` si no existe."""
    mid = db.execute(text("SELECT id FROM networks WHERE code = :c"), {"c": codigo}).scalar()
    if mid is None:
        raise ValueError(f"Red '{codigo}' no encontrado en la base de datos.")
    return int(mid)


def listar_activos(db: Session) -> list[dict[str, Any]]:
    """Lista todos las redes activas con conteos y encuadre geografico.

    Incluye total_nodos/total_tuberias (solo activos) y bbox/centro calculados
    desde los nodos, para que el frontend pinte/centre redes nuevas sin
    hardcodear coordenadas. bbox/centro son None si la red aun no tiene nodos.
    ``teselas_version`` cambia en cada importación y va en la URL de las
    teselas de la red (paso 0A de F27).
    """
    query = text("""
        SELECT m.id, m.code AS codigo, m.name AS nombre, m.department AS departamento, m.population AS poblacion,
               m.is_active AS activo, m.is_demo AS es_demostracion,
            m.tiles_version AS teselas_version,
            (SELECT COUNT(*) FROM nodes n
             WHERE n.network_id = m.id AND n.is_active = true) AS total_nodos,
            (SELECT COUNT(*) FROM pipes t
             WHERE t.network_id = m.id AND t.is_active = true) AS total_tuberias,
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
            d["centro"] = None
        else:
            d["bbox"] = [float(d.pop("xmin")), float(d.pop("ymin")), float(d.pop("xmax")), float(d.pop("ymax"))]
            d["centro"] = [(d["bbox"][0] + d["bbox"][2]) / 2, (d["bbox"][1] + d["bbox"][3]) / 2]
            d.pop("ymin", None)
            d.pop("xmax", None)
            d.pop("ymax", None)
        out.append(d)
    return out


def obtener_por_id(db: Session, red_id: int) -> dict[str, Any] | None:
    """Recupera una red específico por su ID."""
    query = text(f"SELECT {columns('networks')} FROM networks WHERE id = :id;")
    result = db.execute(query, {"id": red_id}).mappings().first()
    return dict(result) if result else None


def crear(db: Session, data: dict[str, Any]) -> dict[str, Any]:
    """Crea una red en la organización del contexto y confirma.

    409 si el nombre visible ya existe en la organización (D-F11-4) o el código
    técnico ya existe en la plataforma.
    """
    from api.services.redes_alta import nombre_libre

    nombre_libre(db, str(data.get("nombre") or ""))
    ocupado = db.execute(text("SELECT 1 FROM aq_taken_network_codes(:c) c WHERE c = :c"), {"c": data.get("codigo")})
    if ocupado.first() is not None:
        raise ErrorDeDominio(409, f"El código de red «{data.get('codigo')}» ya está en uso")
    query = text(f"""
        INSERT INTO networks (code, name, department, population, is_active)
        VALUES (:codigo, :nombre, :departamento, :poblacion, :activo)
        RETURNING {columns("networks")};
    """)
    params = {
        "codigo": data.get("codigo"),
        "nombre": data.get("nombre"),
        "departamento": data.get("departamento"),
        "poblacion": data.get("poblacion"),
        "activo": data.get("activo", True),
    }
    try:
        result = db.execute(query, params).mappings().first()
    except IntegrityError as exc:  # carrera con otra alta del mismo nombre o código
        db.rollback()
        raise ErrorDeDominio(409, "Ya existe una red con ese nombre o código") from exc
    db.commit()
    return dict(result) if result else {}


def sectores_geojson(db: Session, red_id: int) -> dict[str, Any]:
    """Sectores activos de la red como ``FeatureCollection`` (F24a).

    Geometría simplificada a ~1 m y redondeada a 6 decimales: es para dibujar el
    contorno, no para medir. Propiedades: ``codigo``, ``nombre`` y ``nodos``.
    """
    filas = db.execute(
        text("""
        SELECT code AS codigo, name AS nombre, nodes AS nodos,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.00001), 6) AS geometria
          FROM hydraulic_sectors
         WHERE network_id = :r AND is_active = true AND geom IS NOT NULL
         ORDER BY name
    """),
        {"r": red_id},
    ).mappings()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": json.loads(f["geometria"]),
                "properties": {"codigo": f["codigo"], "nombre": f["nombre"], "nodos": f["nodos"]},
            }
            for f in filas
        ],
    }
