# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Consultas de la red hidráulica: nodos, tuberías, series y modelo activo (F10a).

Antes vivía en ``api/routers/red.py``. Aquí quedan las consultas GeoJSON (con
la confianza N0–N3 de cada nodo), la serie simulada de un nodo, el estado
inicial real de válvulas y bombas leído del ``.inp`` activo (la base no lo
guarda y nunca se inventa) y la ruta del modelo para descargarlo.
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

from api.core.errores import ErrorDeDominio

logger = logging.getLogger(__name__)

# Raíz del repositorio (o /app en la imagen): src/api/services/ → tres niveles arriba
RAIZ = Path(__file__).resolve().parent.parent.parent.parent
TIPOS_ENLACE = {"pipe", "valve", "pump"}


def _num(v: Any) -> float | None:
    """NUMERIC → float conservando 0.0 (antes `if v` convertía 0 en None)."""
    return float(v) if v is not None else None


def ruta_modelo(db: Session, codigo_red: str) -> Path:
    """Ruta local del modelo activo de la red (F11: ``ModelStore``; la red se identifica por su código)."""
    from api.services.modelos import ruta_activa_en

    return ruta_activa_en(db, codigo_red)


def exigir_red(db: Session, red_id: int, mensaje: str = "Red no encontrada") -> None:
    """404 con ``mensaje`` si la red no existe."""
    if not db.execute(text("SELECT 1 FROM networks WHERE id = :id"), {"id": red_id}).first():
        raise ErrorDeDominio(404, mensaje)


def niveles_de_confianza(niveles: str) -> list[int]:
    """Lista "0,1,2" → [0, 1, 2]; 400 si no son enteros entre 0 y 3."""
    try:
        lista = sorted({int(x) for x in niveles.split(",") if x.strip()})
    except ValueError as exc:
        raise ErrorDeDominio(400, "niveles debe ser una lista de enteros 0-3") from exc
    if any(n < 0 or n > 3 for n in lista):
        raise ErrorDeDominio(400, "niveles debe estar entre 0 y 3")
    return lista


PAGINA_MAXIMA = 10000


def _siguiente(ids: list[str], limit: int) -> str | None:
    """Cursor de la próxima página (``None`` si esta fue la última)."""
    return ids[-1] if len(ids) == limit and ids else None


def nodos(
    db: Session, red_id: int | None, niveles: str | None, limit: int, offset: int, despues_de: str | None = None
) -> dict[str, Any]:
    """Nodos activos en GeoJSON con su confianza hidráulica (Semana 2), paginados por cursor (F25)."""
    consulta = """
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
    if red_id:
        consulta += " AND n.network_id = :mid"
        params["mid"] = red_id
    if niveles:
        consulta += " AND COALESCE(c.level, 0) = ANY(:niveles)"
        params["niveles"] = niveles_de_confianza(niveles)
    if despues_de is not None:
        consulta += " AND n.id > :despues"
        params["despues"] = despues_de
    consulta += " ORDER BY n.id LIMIT :limit OFFSET :offset"

    features = []
    for row in db.execute(text(consulta), params).fetchall():
        calculada = row.nivel is not None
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
                    "nivel": int(row.nivel) if calculada else 0,
                    "nivel_confianza": row.nivel_confianza if calculada else "topologia",
                    "confianza_calculada": calculada,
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
        "siguiente": _siguiente([str(f["properties"]["id"]) for f in features], limit),  # type: ignore[index]
    }


def serie_nodo(db: Session, red_id: int, nodo_id: str, horas: int) -> dict[str, Any]:
    """Serie horaria simulada del nodo en las últimas ``horas`` hasta la simulación más reciente.

    Lista vacía si no hay simulaciones; nunca se rellenan huecos con valores estimados.
    """
    if not db.execute(
        text("SELECT 1 FROM nodes WHERE network_id = :m AND id = :n"), {"m": red_id, "n": nodo_id}
    ).fetchone():
        raise ErrorDeDominio(404, f"Nodo '{nodo_id}' no existe en la red {red_id}")
    # F8: primero la última hora y luego el rango con valores fijos, para que
    # el planificador lea solo las particiones mensuales de ese rango.
    ultima = db.execute(
        text("SELECT MAX(timestamp) FROM simulation_results WHERE network_id = :m AND node_id = :n"),
        {"m": red_id, "n": nodo_id},
    ).scalar()
    filas = (
        db.execute(
            text("""
        SELECT timestamp, pressure AS presion, demand AS demanda
        FROM simulation_results
        WHERE network_id = :m AND node_id = :n AND timestamp > :desde AND timestamp <= :hasta
        ORDER BY timestamp
    """),
            {"m": red_id, "n": nodo_id, "desde": ultima - timedelta(hours=horas), "hasta": ultima},
        ).fetchall()
        if ultima is not None
        else []
    )
    return {
        "nodo_id": nodo_id,
        "red_id": red_id,
        "fuente": "resultados_simulacion",
        "puntos": [
            {"timestamp": r.timestamp.isoformat(), "presion_mca": _num(r.presion), "demanda_lps": _num(r.demanda)}
            for r in filas
        ],
    }


def nodo(db: Session, nodo_id: str) -> dict[str, Any]:
    """Detalle de un nodo activo con su última presión simulada; 404 si no existe."""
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
        {"nid": nodo_id},
    ).fetchone()
    if not row:
        raise ErrorDeDominio(404, f"Nodo {nodo_id} no encontrado o inactivo")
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


def estados_iniciales_enlaces(db: Session, codigos: set[str]) -> dict[tuple[str, str], str]:
    """{(codigo_red, enlace): 'open'|'closed'} de válvulas y bombas, leído del ``.inp`` activo."""
    from wntr.network import LinkStatus

    estados: dict[tuple[str, str], str] = {}
    for codigo in codigos:
        inp = ruta_modelo(db, codigo)
        if not inp.exists():
            continue
        try:
            wn = wntr.network.WaterNetworkModel(str(inp))
        except Exception as e:  # modelo corrupto: no inventar estados
            logger.warning("No se pudo leer %s para estados de enlaces: %s", inp, e, exc_info=True)
            continue
        for name in list(wn.valve_name_list) + list(wn.pump_name_list):
            st = wn.get_link(name).initial_status
            estados[(codigo, name)] = "closed" if st == LinkStatus.Closed else "open"
    return estados


def tuberias(
    db: Session,
    red_id: int | None,
    material: str | None,
    tipo: str | None,
    limit: int,
    despues_de: str | None = None,
) -> dict[str, Any]:
    """Enlaces activos en GeoJSON, con el estado inicial real de válvulas y bombas; paginados por cursor (F25)."""
    consulta = """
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
    if red_id:
        consulta += " AND t.network_id = :mid"
        params["mid"] = red_id
    if material:
        consulta += " AND UPPER(t.material) LIKE UPPER(:mat)"
        params["mat"] = f"%{material}%"
    tipos = [x.strip().lower() for x in tipo.split(",")] if tipo else []
    if tipos:
        invalidos = set(tipos) - TIPOS_ENLACE
        if invalidos:
            raise ErrorDeDominio(400, f"Tipos inválidos: {sorted(invalidos)}")
        consulta += " AND t.type = ANY(:tipos)"
        params["tipos"] = tipos
    if despues_de is not None:
        consulta += " AND t.id > :despues"
        params["despues"] = despues_de
    consulta += " ORDER BY t.id LIMIT :limit"

    filas = db.execute(text(consulta), params).fetchall()
    estados = estados_iniciales_enlaces(db, {r.red_codigo for r in filas if r.tipo in ("valve", "pump")})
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
                "estado_inicial": estados.get((row.red_codigo, row.id)),
            },
        }
        for row in filas
    ]
    return {
        "type": "FeatureCollection",
        "features": features,
        "count": len(features),
        "siguiente": _siguiente([str(r.id) for r in filas], limit),
    }


def estadisticas(db: Session) -> dict[str, Any]:
    """Contadores de la red completa, sin GeoJSON."""
    ultima = db.execute(text("SELECT MAX(timestamp) FROM simulation_results")).scalar()
    return {
        "total_nodos": db.execute(text("SELECT COUNT(*) FROM nodes WHERE is_active = true")).scalar(),
        "total_tuberias": db.execute(text("SELECT COUNT(*) FROM pipes WHERE is_active = true")).scalar(),
        "redes_activas": db.execute(
            text("SELECT COUNT(DISTINCT network_id) FROM nodes WHERE is_active = true")
        ).scalar(),
        "ultima_simulacion": ultima.isoformat() if ultima else None,
        "status": "operativa",
    }


def modelo_para_descarga(db: Session, red_id: int) -> tuple[Path, str]:
    """Ruta del ``.inp`` activo, comprobado con WNTR, y su SHA-256."""
    codigo = db.execute(text("SELECT code AS codigo FROM networks WHERE id = :mid"), {"mid": red_id}).scalar()
    if not codigo:
        raise ErrorDeDominio(404, "Red hidráulica no encontrada")
    ruta = ruta_modelo(db, codigo)
    if not ruta.exists():
        raise ErrorDeDominio(404, f"Modelo INP no encontrado para la red '{codigo}'")
    try:
        wntr.network.WaterNetworkModel(str(ruta))
    except Exception as e:
        raise ErrorDeDominio(500, f"Modelo INP corrupto o inválido: {str(e)}") from e
    return ruta, hashlib.sha256(ruta.read_bytes()).hexdigest()
