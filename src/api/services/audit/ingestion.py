# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Ingestion and topological clean-up of audit projects (week 3).

Everything happens IN MEMORY: the file is read in a temporary folder and diagnosed, and
only then (if nothing blocks it) does the router store it in the audit folder, never in
epanet/modelos/.

- Reading and CRS (F25): the same single ingestion service as "Add network"
  (`api.services.ingestion`): detected encoding, unsupported sections set aside,
  MAGNA-SIRGAS/WGS84 catalogue checked against pyproj and georeferencing with control
  points. If there is more than one plausible candidate (the Gauss-Krüger origins share
  false easting/northing) the user has to choose.
- Geometry: each stretch keeps its [VERTICES]; geometric lengths are computed
  geodesically (WGS84) on the reprojected polyline.
"""

from __future__ import annotations

import hashlib
import logging
import math
from collections import defaultdict
from typing import Any

import networkx as nx
from pyproj import Geod
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.stored_json import to_stored
from api.services.ingestion import crs as crs_mod
from api.services.ingestion.reader import ParsedModel, ReadError, read_inp

logger = logging.getLogger(__name__)

SUPPORTED_CRS = tuple(sorted(crs_mod.catalog()))
BBOX_COLOMBIA = crs_mod.BBOX_COLOMBIA
LENGTH_TOL = 0.10  # 10 % between the declared and the geometric length
COINCIDENT_NODES_TOL_M = 0.5
MAX_BYTES = 20 * 1024 * 1024
# F26 step 0: with 5 m, 3 false connections appeared in a dense network (cerete_demo_v10); with 2 m, exactly the
# declared ones. Each candidate carries its distance so the user decides; the radius can be widened per request.
DEFAULT_CONNECTION_RADIUS_M = 2.0
_GEOD = Geod(ellps="WGS84")


class IngestionError(ValueError):
    def __init__(self, message: str, http_status: int = 422, extra: dict[str, Any] | None = None):
        super().__init__(message)
        self.http_status = http_status
        self.extra = extra or {}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def scan_pipes_text(text_value: str) -> list[dict[str, Any]]:
    """
    Check of [PIPES] on the raw text. EPANET rejects the whole file (Error 200) on a
    non-positive diameter or roughness without saying where; this reports the exact stretch
    and value.
    """
    problems: list[dict[str, Any]] = []
    en_pipes = False
    for line in text_value.splitlines():
        t = line.split(";")[0].strip()
        if not t:
            continue
        if t.startswith("["):
            en_pipes = t.upper() == "[PIPES]"
            continue
        if not en_pipes:
            continue
        parts = t.split()
        if len(parts) < 6:
            problems.append(
                {
                    "codigo": "TUBERIA_INCOMPLETA",
                    "severidad": "bloqueante",
                    "elemento_tipo": "tuberia",
                    "elemento_id": parts[0],
                    "mensaje": "Línea de tubería incompleta (faltan longitud, diámetro o rugosidad)",
                    "valor": None,
                }
            )
            continue
        tid = parts[0]
        for idx, code, name in (
            (3, "LONGITUD_NO_POSITIVA", "Longitud"),
            (4, "DIAMETRO_NO_POSITIVO", "Diámetro"),
            (5, "RUGOSIDAD_NO_POSITIVA", "Rugosidad"),
        ):
            try:
                v = float(parts[idx])
            except ValueError:
                v = float("nan")
            if not (v > 0):
                problems.append(
                    {
                        "codigo": code,
                        "severidad": "bloqueante",
                        "elemento_tipo": "tuberia",
                        "elemento_id": tid,
                        "mensaje": f"{name} nula, negativa o no numérica",
                        "valor": None if math.isnan(v) else v,
                    }
                )
    return problems


def read_model(content: bytes) -> ParsedModel:
    """Shared reading (F25) with the audit's limits; errors as `IngestionError`."""
    try:
        return read_inp(content, MAX_BYTES)
    except ReadError as exc:
        if exc.http_status == 400:
            raise IngestionError(str(exc), 400) from exc
        # F26 step 0: each identifier that is too long appears in the preliminary report (diagnosis) with its section
        # and line, not only in the message.
        problems = [
            {
                "codigo": "ID_LARGO_EPANET",
                "severidad": "bloqueante",
                "elemento_tipo": "tuberia" if x["seccion"] in ("[PIPES]", "[PUMPS]", "[VALVES]") else "nodo",
                "elemento_id": x["id"],
                "mensaje": f"Identificador de {x['caracteres']} caracteres en {x['seccion']} (línea {x['linea']}): "
                "EPANET admite hasta 31",
                "valor": x["caracteres"],
            }
            for x in exc.extra.get("identificadores_largos", [])
        ] or scan_pipes_text(content.decode("latin-1"))
        if problems:
            raise IngestionError(
                str(exc)
                if exc.extra.get("identificadores_largos")
                else "El modelo tiene errores que impiden simularlo; corríjalos y vuelva a cargarlo",
                422,
                {
                    "diagnostico": {
                        "problemas": problems,
                        "bloqueantes": len(problems),
                        "advertencias": 0,
                        "apto_para_auditoria": False,
                    }
                },
            ) from exc
        raise IngestionError(str(exc), 422, exc.extra) from exc


def points_from_json(text_value: str | None) -> list[dict[str, Any]] | None:
    """Control points sent as JSON in a form (None if absent)."""
    if not text_value:
        return None
    import json

    try:
        data = json.loads(text_value)
    except ValueError as exc:
        raise IngestionError("control_points debe ser una lista JSON de puntos", 422) from exc
    if not isinstance(data, list):
        raise IngestionError("control_points debe ser una lista JSON de puntos", 422)
    return [to_stored(p) if isinstance(p, dict) else p for p in data]


def load_model(content: bytes) -> Any:
    """WNTR model from bytes (detected encoding, single ingestion service)."""
    return read_model(content).wn


def _all_coordinates(wn: Any) -> list[tuple[float, float]]:
    pts = [tuple(wn.get_node(n).coordinates) for n in wn.node_name_list]
    for enl in wn.link_name_list:
        pts.extend(tuple(v) for v in (getattr(wn.get_link(enl), "vertices", None) or []))
    return [(float(x), float(y)) for x, y in pts]


def crs_candidates(points: list[tuple[float, float]]) -> list[str]:
    """Systems of the catalogue that place the whole model in Colombia (one per location)."""
    return [c.code for c in crs_mod.candidates(points)]


def resolve_crs(wn: Any, requested_crs: str | None) -> tuple[str, bool, list[str]]:
    points = _all_coordinates(wn)
    cands = crs_candidates(points)
    if requested_crs:
        try:
            system = crs_mod.validate_chosen(requested_crs, points)
        except crs_mod.CrsError as exc:
            raise IngestionError(str(exc), 422, {"crs_candidatos": cands, **exc.extra}) from exc
        return system.code, False, cands
    if len(cands) == 1:
        return cands[0], True, cands
    if not cands:
        raise IngestionError(
            "No se reconoce el sistema de coordenadas: con ningún sistema MAGNA-SIRGAS o WGS84 el modelo cae en "
            "Colombia. Georreferéncielo con puntos de control.",
            422,
            {"crs_candidatos": [], "requiere_puntos_control": True},
        )
    raise IngestionError(
        "El sistema de coordenadas es ambiguo; elija uno de los candidatos",
        422,
        {"crs_candidatos": cands, "requiere_crs": True},
    )


def build_geojson(wn: Any, crs: str, georeference: dict[str, Any] | None = None) -> dict[str, Any]:
    """Nodes and stretches in EPSG:4326, keeping the vertices of each stretch."""
    proj = crs_mod.transformer(georeference or {"metodo": "epsg", "crs": crs})
    if proj is None:
        raise IngestionError("El modelo no tiene coordenadas: no se puede auditar sobre el mapa", 422)

    feats = []
    for n in wn.node_name_list:
        node = wn.get_node(n)
        lon, lat = proj(*node.coordinates)
        props = {"id": n, "elemento": "nodo", "tipo": node.node_type.lower()}
        if node.node_type == "Junction":
            props["elevacion_m"] = float(node.elevation)
            tsl = node.demand_timeseries_list
            props["demanda_base_lps"] = float(tsl[0].base_value) * 1000 if tsl and len(tsl) else 0.0
        elif node.node_type == "Tank":
            props["elevacion_m"] = float(node.elevation)
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props})
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        a, b = wn.get_node(link.start_node_name), wn.get_node(link.end_node_name)
        raw_values = (
            [tuple(a.coordinates)]
            + [tuple(v) for v in (getattr(link, "vertices", None) or [])]
            + [tuple(b.coordinates)]
        )
        coords = [list(proj(x, y)) for x, y in raw_values]
        geo_len = sum(
            _GEOD.inv(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])[2] for i in range(len(coords) - 1)
        )
        props = {
            "id": enl,
            "elemento": "tuberia",
            "tipo": str(link.link_type).lower(),
            "nodo_inicio": link.start_node_name,
            "nodo_fin": link.end_node_name,
            "n_vertices": len(raw_values) - 2,
            "longitud_geometrica_m": round(geo_len, 2),
        }
        if link.link_type == "Pipe":
            props.update(
                longitud_m=float(link.length), diametro_mm=float(link.diameter) * 1000, rugosidad=float(link.roughness)
            )
        feats.append(
            {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords}, "properties": props}
        )
    return {"type": "FeatureCollection", "features": feats}


def detect_connections(db: Session, network_id: int, geojson: dict[str, Any], radius_m: float) -> list[dict[str, Any]]:
    """Nearest existing node (≤ radius) to each node of the project, through PostGIS."""
    pts = [
        (f["properties"]["id"], f["geometry"]["coordinates"])
        for f in geojson["features"]
        if f["properties"]["elemento"] == "nodo"
    ]
    if not pts:
        return []
    rows = db.execute(
        text("""
            SELECT p.id_proyecto, e.id AS existing_node, e.dist
            FROM unnest(CAST(:ids AS text[]), CAST(:lons AS float8[]), CAST(:lats AS float8[]))
                 AS p(id_proyecto, lon, lat)
            CROSS JOIN LATERAL (
                SELECT n.id, ST_Distance(n.geom::geography,
                                         ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)::geography) AS dist
                FROM nodes n
                WHERE n.network_id = :m AND n.is_active AND n.geom IS NOT NULL
                  AND ST_DWithin(n.geom::geography,
                                 ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)::geography, :r)
                ORDER BY dist LIMIT 1
            ) e
            ORDER BY e.dist
        """),
        {
            "ids": [p[0] for p in pts],
            "lons": [p[1][0] for p in pts],
            "lats": [p[1][1] for p in pts],
            "m": network_id,
            "r": radius_m,
        },
    ).fetchall()
    return [
        {"nodo_proyecto": r[0], "nodo_existente": r[1], "distancia_m": round(float(r[2]), 2), "confirmado": False}
        for r in rows
    ]


# Nodes of the existing network listed as demand that may be replaced (D-F11-8)
MAX_EXISTING_DEMAND = 500


def detect_existing_demand(
    db: Session, network_id: int, geojson: dict[str, Any], radius_m: float
) -> list[dict[str, Any]]:
    """Nodes of the existing network with demand inside the project's area (F27b, D-F11-8).

    The area is the convex hull of the project's nodes with a margin equal to the connection
    radius (it includes the connection nodes). It is a proposal: the user confirms which ones
    the project now serves; none comes confirmed.
    """
    pts = [f["geometry"]["coordinates"] for f in geojson["features"] if f["properties"]["elemento"] == "nodo"]
    if not pts:
        return []
    rows = db.execute(
        text("""
            WITH area AS (
                SELECT ST_ConvexHull(ST_Collect(ST_SetSRID(ST_MakePoint(t.lon, t.lat), 4326))) AS g
                FROM unnest(CAST(:lons AS float8[]), CAST(:lats AS float8[])) AS t(lon, lat)
            )
            SELECT n.id, n.base_demand
            FROM nodes n, area
            WHERE n.network_id = :m AND n.is_active AND n.type = 'junction' AND n.geom IS NOT NULL
              AND COALESCE(n.base_demand, 0) > 0
              AND ST_DWithin(n.geom::geography, area.g::geography, :r)
            ORDER BY n.base_demand DESC, n.id
            LIMIT :lim
        """),
        {
            "lons": [p[0] for p in pts],
            "lats": [p[1] for p in pts],
            "m": network_id,
            "r": radius_m,
            "lim": MAX_EXISTING_DEMAND,
        },
    ).fetchall()
    return [{"nodo": r[0], "demanda_lps": round(float(r[1]), 4), "confirmado": False} for r in rows]


def design_demand_lps(wn: Any) -> float:
    """Total base demand of the project's junctions (L/s), to compare it with the existing one."""
    total = 0.0
    for j in wn.junction_name_list:
        tsl = wn.get_node(j).demand_timeseries_list
        total += sum(float(ts.base_value) for ts in tsl) if tsl else 0.0
    return round(total * 1000, 4)


def diagnose(wn: Any, geojson: dict[str, Any], kind: str, connections: list[dict[str, Any]]) -> dict[str, Any]:
    """Topological clean-up: blocking findings prevent the audit; warnings are reported."""
    problems: list[dict[str, Any]] = []

    def add(
        code: str,
        severity: str,
        element_type: str,
        element_id: str | None,
        message: str,
        value: Any = None,
    ) -> None:
        problems.append(
            {
                "codigo": code,
                "severidad": severity,
                "elemento_tipo": element_type,
                "elemento_id": element_id,
                "mensaje": message,
                "valor": value,
            }
        )

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        g.add_edge(link.start_node_name, link.end_node_name)

    # Nodes without any connection
    for n in wn.node_name_list:
        if g.degree(n) == 0:
            add("NODO_HUERFANO", "bloqueante", "nodo", n, "Nodo sin ninguna tubería conectada")

    # Components without a source (reservoir or tank) or a connection to the existing network
    sources = set(wn.reservoir_name_list) | set(wn.tank_name_list)
    with_connection = {e["nodo_proyecto"] for e in connections}
    components = [c for c in nx.connected_components(g) if len(c) > 1]
    for comp in sorted(components, key=len, reverse=True):
        if comp & sources:
            continue
        if kind == "ampliacion" and comp & with_connection:
            continue
        sample = sorted(comp)[:5]
        add(
            "COMPONENTE_SIN_FUENTE",
            "bloqueante",
            "componente",
            ",".join(sample),
            f"Componente aislado de {len(comp)} nodos sin embalse, tanque"
            + (" ni empalme con la red existente" if kind == "ampliacion" else ""),
            len(comp),
        )

    feats = {
        f["properties"]["id"]: f["properties"] for f in geojson["features"] if f["properties"]["elemento"] == "tuberia"
    }
    for enl in wn.pipe_name_list:
        p = wn.get_link(enl)
        if not (p.length > 0):
            add("LONGITUD_NO_POSITIVA", "bloqueante", "tuberia", enl, "Longitud nula o negativa", float(p.length))
        if not (p.diameter > 0) or math.isnan(p.diameter):
            add(
                "DIAMETRO_NO_POSITIVO",
                "bloqueante",
                "tuberia",
                enl,
                "Diámetro nulo o negativo",
                float(p.diameter) * 1000,
            )
        if not (p.roughness > 0):
            add("RUGOSIDAD_NO_POSITIVA", "bloqueante", "tuberia", enl, "Rugosidad nula o negativa", float(p.roughness))
        geo = feats.get(enl, {}).get("longitud_geometrica_m")
        if p.length > 0 and geo and geo > 0.5 and abs(p.length - geo) / geo > LENGTH_TOL:
            add(
                "LONGITUD_INCONSISTENTE",
                "advertencia",
                "tuberia",
                enl,
                f"Longitud declarada {p.length:.1f} m vs geométrica {geo:.1f} m (> {int(LENGTH_TOL * 100)} %)",
                float(p.length),
            )

    zero_elevation = [j for j in wn.junction_name_list if float(wn.get_node(j).elevation) == 0.0]
    if zero_elevation and len(zero_elevation) == len(wn.junction_name_list):
        # F27b: having no elevation at all is not "a value missing in one node"; it is said once, first
        add(
            "COTA_CERO_EN_TODOS",
            "advertencia",
            "red",
            None,
            f"Los {len(zero_elevation)} nudos tienen cota 0 m: el modelo no trae elevaciones y las presiones "
            "calculadas no corresponden al terreno",
        )
    for j in zero_elevation:
        add("COTA_CERO", "advertencia", "nodo", j, "Cota igual a 0 m: verificar si falta el dato")

    # Nodes that almost coincide and are not joined (possibly a forgotten connection)
    coords = {
        f["properties"]["id"]: f["geometry"]["coordinates"]
        for f in geojson["features"]
        if f["properties"]["elemento"] == "nodo"
    }
    cells = defaultdict(list)
    for n, (lon, lat) in coords.items():
        cells[(round(lon, 5), round(lat, 5))].append(n)
    seen = set()
    for group in cells.values():
        for i in range(len(group)):
            for k in range(i + 1, len(group)):
                a, b = group[i], group[k]
                d = _GEOD.inv(*coords[a], *coords[b])[2]
                if d < COINCIDENT_NODES_TOL_M and not g.has_edge(a, b) and (a, b) not in seen:
                    seen.add((a, b))
                    add(
                        "NODOS_COINCIDENTES",
                        "advertencia",
                        "nodo",
                        f"{a},{b}",
                        f"Nodos a {d:.2f} m sin tubería entre ellos (¿empalme olvidado?)",
                        round(d, 3),
                    )

    if kind == "ampliacion":
        # F27b (D-F11-6): whatever cannot be coupled is said here, before the project is created
        from api.services.audit.rules_engine import uncoupleable_elements

        for f in uncoupleable_elements(wn):
            add(
                "ELEMENTO_NO_ACOPLABLE",
                "bloqueante",
                "tuberia",
                f["elemento_id"],
                f"{f['tipo']} que no se puede acoplar con la red existente: {f['motivo']}",
            )

    if kind == "ampliacion" and not connections:
        add(
            "SIN_EMPALMES",
            "bloqueante",
            "proyecto",
            "-",
            "Ampliación sin ningún nodo cercano a la red existente: no se puede acoplar",
        )

    blocked = sum(1 for p in problems if p["severidad"] == "bloqueante")
    return {
        "resumen": {
            "nodos": len(wn.node_name_list),
            "nudos": len(wn.junction_name_list),
            "embalses": len(wn.reservoir_name_list),
            "tanques": len(wn.tank_name_list),
            "tuberias": len(wn.pipe_name_list),
            "valvulas": len(wn.valve_name_list),
            "bombas": len(wn.pump_name_list),
            "componentes": len(components),
            "tramos_con_vertices": sum(1 for f in feats.values() if f.get("n_vertices", 0) > 0),
            "unidades": str(wn.options.hydraulic.inpfile_units),
            "formula_perdidas": str(wn.options.hydraulic.headloss),
        },
        "problemas": problems,
        "bloqueantes": blocked,
        "advertencias": len(problems) - blocked,
        "apto_para_auditoria": blocked == 0,
    }


def analyze(
    db: Session,
    content: bytes,
    kind: str,
    crs: str | None,
    target_network_id: int | None,
    connection_radius_m: float,
    control_points: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Full pipeline in memory. Writes nothing."""
    if kind not in ("diseno_nuevo", "ampliacion"):
        raise IngestionError("tipo debe ser 'diseno_nuevo' o 'ampliacion'", 422)
    if kind == "ampliacion" and not target_network_id:
        raise IngestionError("Una ampliación requiere la red existente (red_objetivo_id)", 422)
    if (
        target_network_id
        and not db.execute(text("SELECT 1 FROM networks WHERE id = :m"), {"m": target_network_id}).fetchone()
    ):
        raise IngestionError("La red existente indicada no existe", 404)

    parsed = read_model(content)
    wn = parsed.wn
    georeference = None
    if control_points:
        from api.services.ingestion.import_report import resolve_georeference

        try:
            georeference = resolve_georeference(parsed, control_points=control_points)
        except crs_mod.CrsError as exc:
            raise IngestionError(str(exc), 422, exc.extra) from exc
        candidates: list[str] = []
        source_crs, detected = "LOCAL", False
    else:
        source_crs, detected, candidates = resolve_crs(wn, crs)
    geojson = build_geojson(wn, source_crs, georeference)
    connections = detect_connections(db, target_network_id, geojson, connection_radius_m) if target_network_id else []
    existing_demand = (
        detect_existing_demand(db, target_network_id, geojson, connection_radius_m)
        if kind == "ampliacion" and target_network_id
        else []
    )
    diag = diagnose(wn, geojson, kind, connections)
    diag["resumen"]["demanda_proyecto_lps"] = design_demand_lps(wn)
    diag["resumen"]["demanda_existente_en_area_lps"] = round(sum(d["demanda_lps"] for d in existing_demand), 4)
    if kind == "ampliacion":
        # F24c (D-M2-5): the art. 61 limit for existing users comes from the design population of the existing system;
        # without it, it stays as a parameter to confirm (it is not assumed).
        population = db.execute(
            text("SELECT population FROM networks WHERE id = :m"), {"m": target_network_id}
        ).scalar()
        if population is None:
            diag["problemas"].append(
                {
                    "codigo": "POBLACION_SISTEMA_POR_CONFIRMAR",
                    "severidad": "advertencia",
                    "elemento_tipo": "red",
                    "elemento_id": str(target_network_id),
                    "mensaje": "Parámetro por confirmar: la red existente no declara su población de diseño; sin ella no "
                    "se elige el límite del art. 61 (15 o 10 mca) para los usuarios existentes y el impacto queda sin "
                    "evaluar. Regístrela en la red antes de auditar.",
                    "valor": None,
                }
            )
            diag["advertencias"] = diag.get("advertencias", 0) + 1
    return {
        "sha256": sha256_bytes(content),
        "crs": {
            "origen": source_crs,
            "detectado": detected,
            "candidatos": candidates,
            "georreferencia": georeference,
            "codificacion": parsed.decoded.encoding,
        },
        "diagnostico": diag,
        "empalmes": connections,
        "demanda_existente": existing_demand,
        "geojson": geojson,
        "unidades": diag["resumen"]["unidades"],
        "formula_perdidas": diag["resumen"]["formula_perdidas"],
    }
