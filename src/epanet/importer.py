#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Import of an EPANET network (``.inp``) into PostgreSQL/PostGIS.

Two separate stages (F10b) connected to the single ingestion service (F25):

1. **Reading** (`read_model`): the ``.inp`` is read with
   `api.services.ingestion.reader.read_inp` (detected encoding, unsupported sections set aside
   and reported) and turned into a `NetworkModel`. The coordinates are reprojected to WGS84 with
   the network's georeference (`api.services.ingestion.crs`): an EPSG of the MAGNA-SIRGAS/WGS84
   catalogue, control points or "without coordinates". Without a georeference (networks from
   before F25) they are read as WGS84, as always.
2. **Persistence** (`persist_model`): psycopg 3's binary ``COPY`` to temporary tables and one
   *upsert* per table (`api.core.bulk_copy`). The geometry is built in PostGIS with
   ``ST_Transform(ST_SetSRID(…, srid), 4326)``; the stretches keep their ``[VERTICES]``. A node
   without coordinates gets a null geometry (the network is simulated but not drawn).

Typical use: the import function with ``(inp_path, network_code)`` opens and commits its own
transaction; with ``db=session`` it writes in the caller's transaction without committing.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger(__name__)

SRID_WGS84 = 4326


# ─── Intermediate model (what F25 produces from the ingestion service) ──────


@dataclass(frozen=True)
class ModelNode:
    """Junction, reservoir or tank, with its coordinates in the model's ``srid``."""

    id: str
    kind: str  # junction | reservoir | tank
    elevation: float
    base_demand_lps: float
    pattern: str | None
    initial_quality: float
    x: float | None
    y: float | None
    sector: str | None = None  # sector tag from [TAGS] (F27 step 0A)
    tag: str | None = None  # raw tag from [TAGS] (F24a: hydrant, sensor, meter…)


@dataclass(frozen=True)
class ModelLink:
    """Pipe, valve or pump, with the coordinates of its two ends."""

    id: str
    kind: str  # pipe | valve | pump
    start_node: str
    end_node: str
    length_m: float | None  # None in valves and pumps: EPANET does not define their length
    diameter_mm: float | None  # None in pumps: EPANET does not define their diameter
    roughness: float | None  # pipes only
    material: str | None
    installation_year: int | None
    x1: float | None
    y1: float | None
    x2: float | None
    y2: float | None
    vertices: tuple[tuple[float, float], ...] = ()
    valve_type: str | None = None  # PRV, PSV, PBV, FCV, TCV, GPV (F24a)
    initial_status: str | None = None  # abierta | cerrada | activa (F24a, from [STATUS])
    setpoint: float | None = None  # setting of the valve in the model's units (F24a)

    def wkt(self) -> str | None:
        """Polyline start → vertices → end, or ``None`` if an end is missing."""
        if self.x1 is None or self.y1 is None or self.x2 is None or self.y2 is None:
            return None
        points = [(self.x1, self.y1), *self.vertices, (self.x2, self.y2)]
        return "LINESTRING(" + ", ".join(f"{x!r} {y!r}" for x, y in points) + ")"


@dataclass(frozen=True)
class ModelPattern:
    """Demand pattern (up to 24 multipliers)."""

    name: str
    multipliers: list[float]


@dataclass
class NetworkModel:
    """Network ready to be stored: what the reading hands to the persistence."""

    nodes: list[ModelNode] = field(default_factory=list)
    links: list[ModelLink] = field(default_factory=list)
    patterns: list[ModelPattern] = field(default_factory=list)
    srid: int = SRID_WGS84
    statistics: dict[str, int] = field(default_factory=dict)
    skipped: dict[str, int] = field(default_factory=lambda: {"nodos": 0, "enlaces": 0, "patrones": 0})
    nodes_without_coordinates: int = 0


# ─── Utilidades ─────────────────────────────────────────────────────────────


def get_default_inp_path(network_code: str) -> Path:
    """Local path of the network's active model (F11: ``ModelStore``; adopts ``red_activa.inp`` if it has no version)."""
    from api.tasks.modelo_activo import ruta_activa

    return ruta_activa(network_code)


def validate_inp_file(inp_path: Path) -> bool:
    """Checks that the file exists, is not empty and has the basic sections."""
    if not inp_path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {inp_path}")

    if inp_path.stat().st_size == 0:
        raise ValueError(f"Archivo vacio: {inp_path}")

    from api.services.ingestion.encoding import decode

    content = decode(inp_path.read_bytes()).text_value.upper()

    missing = [s for s in ("[JUNCTIONS]", "[PIPES]") if s not in content]
    if missing:
        logger.warning(f"Secciones EPANET no encontradas: {missing}")
        return False
    return True


def get_network_stats(wn: Any) -> dict[str, int]:
    """Count of elements of the WNTR model."""
    return {
        "junctions": len(wn.junction_name_list),
        "reservoirs": len(wn.reservoir_name_list),
        "tanks": len(wn.tank_name_list),
        "pipes": len(wn.pipe_name_list),
        "valves": len(wn.valve_name_list),
        "pumps": len(wn.pump_name_list),
        "patterns": len(getattr(wn, "pattern_name_list", [])),
    }


# ─── Etapa 1: lectura ───────────────────────────────────────────────────────


Transform = Callable[[float, float], tuple[float, float]]
# Roughness: WNTR keeps D-W in metres; the database keeps it in mm (numeric(10,4) is not enough for 0.00015 m). H-W (C)
# and C-M (Manning's n) go as they are.
_ROUGHNESS_FACTOR = {"D-W": 1000.0}


def _demands(node: Any) -> tuple[float, str | None]:
    """Sum of the base demands (all categories, in l/s) and the pattern of the first one."""
    series = getattr(node, "demand_timeseries_list", None)
    if not series or len(series) == 0:
        return 0.0, None
    total = sum(float(d.base_value) for d in series) * 1000  # WNTR in m3/s
    return total, (series[0].pattern_name or None)


def _point(coords: tuple[float, float], transform: Transform | None, has_it: bool) -> tuple[float | None, float | None]:
    if transform is None or not has_it:
        return None, None
    x, y = transform(float(coords[0]), float(coords[1]))
    return x, y


_VALVE_TYPES = {"PRV", "PSV", "PBV", "FCV", "TCV", "GPV"}
_STATUSES = {"OPEN": "abierta", "CLOSED": "cerrada", "ACTIVE": "activa"}


def _label(node: Any) -> str | None:
    """Raw ``[TAGS]`` tag (F24a), cut to the column; ``None`` if it has none."""
    tag = str(getattr(node, "tag", None) or "").strip()
    return tag[:64] or None


def _valve_attributes(link: Any, kind: str) -> tuple[str | None, str | None, float | None]:
    """Type, initial status and setting of a link (F24a). Without data, ``None``: never a made-up type."""
    status = _STATUSES.get(str(getattr(link, "initial_status", "")).split(".")[-1].upper())
    if kind != "valve":
        return None, status, None
    tv = str(getattr(link, "valve_type", "") or "").upper()
    setpoint = getattr(link, "initial_setting", None)
    try:
        setpoint_f = float(setpoint) if setpoint is not None and tv != "GPV" else None
    except TypeError, ValueError:
        setpoint_f = None
    return (tv if tv in _VALVE_TYPES else None), status, setpoint_f


def _measured(link: Any, attribute: str) -> float | None:
    """Positive measure of the link in SI units, or ``None`` if the model does not have it: never an assumed value."""
    value = getattr(link, attribute, None)
    return float(value) if value is not None and float(value) > 0 else None


def _node(wn: Any, name: str, transform: Transform | None, has_coord: bool, sector: str | None = None) -> ModelNode:
    node = wn.get_node(name)
    kind = type(node).__name__.lower()
    if kind not in ("junction", "reservoir", "tank"):
        kind = "junction"
    demand, pattern = _demands(node)
    x, y = _point(node.coordinates, transform, has_coord)
    return ModelNode(
        id=name,
        kind=kind,
        elevation=float(getattr(node, "elevation", 0) or 0),
        base_demand_lps=demand,
        pattern=pattern,
        # S0 (P1-04): the file's value; EPANET defines 0 if [QUALITY] does not have the node (it used to be 1.0)
        initial_quality=float(node.initial_quality or 0.0),
        x=x,
        y=y,
        sector=sector,
        tag=_label(node),
    )


def _link(
    wn: Any, name: str, transform: Transform | None, with_coord: set[str] | None, roughness_factor: float
) -> ModelLink:
    link = wn.get_link(name)
    # link_type ('Pipe'|'Valve'|'Pump') is the EPANET category; the class name (PowerPump, PRValve…) is no use for
    # that.
    kind = str(link.link_type).lower()
    if kind not in ("pipe", "valve", "pump"):
        raise ValueError(f"Tipo de enlace desconocido: {link.link_type}")
    a, b = link.start_node_name, link.end_node_name
    x1, y1 = _point(wn.get_node(a).coordinates, transform, with_coord is None or a in with_coord)
    x2, y2 = _point(wn.get_node(b).coordinates, transform, with_coord is None or b in with_coord)
    vertices: tuple[tuple[float, float], ...] = ()
    if transform is not None and x1 is not None and x2 is not None:
        vertices = tuple(transform(float(v[0]), float(v[1])) for v in (getattr(link, "vertices", None) or []))
    diameter_m = _measured(link, "diameter")
    year = getattr(link, "year_installed", None)
    roughness = _measured(link, "roughness")
    valve_type, initial_status, setpoint = _valve_attributes(link, kind)
    return ModelLink(
        id=name,
        kind=kind,
        start_node=a,
        end_node=b,
        length_m=_measured(link, "length"),
        diameter_mm=diameter_m * 1000 if diameter_m is not None else None,
        roughness=roughness * roughness_factor if roughness is not None else None,
        material=getattr(link, "material", None),
        installation_year=int(year) if year is not None else None,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        vertices=vertices,
        valve_type=valve_type,
        initial_status=initial_status,
        setpoint=setpoint,
    )


def _pattern(wn: Any, name: str) -> ModelPattern | None:
    multipliers = wn.get_pattern(name).multipliers
    if len(multipliers) == 0:
        return None
    first_items = multipliers[:24]
    if hasattr(first_items, "tolist"):
        first_items = first_items.tolist()
    return ModelPattern(name=name, multipliers=[float(v) for v in first_items])


def model_from_wntr(
    wn: Any,
    transform: Transform | None = None,
    with_coordinates: set[str] | None = None,
    sectors: dict[str, str] | None = None,
) -> NetworkModel:
    """
    Turns a WNTR model into a `NetworkModel` with WGS84 coordinates.

    ``transform`` takes the model's coordinates to (lon, lat); without it (network without
    coordinates) no element has geometry. ``with_coordinates`` are the nodes with a row in
    ``[COORDINATES]`` (``None``: all). An element that cannot be read is skipped, logged and
    counted as skipped. ``sectors`` gives each node its sector from ``[TAGS]``.
    """
    sectors = sectors or {}
    if transform is None and with_coordinates is None:
        transform = lambda x, y: (x, y)  # noqa: E731 - compatibilidad: coordenadas tal cual (WGS84)
    model = NetworkModel(statistics=get_network_stats(wn))
    roughness_factor = _ROUGHNESS_FACTOR.get(str(wn.options.hydraulic.headloss).upper(), 1.0)
    for name in list(wn.junction_name_list) + list(wn.reservoir_name_list) + list(wn.tank_name_list):
        try:
            node = _node(wn, name, transform, with_coordinates is None or name in with_coordinates, sectors.get(name))
        except Exception as e:
            logger.error(f"Error leyendo nodo '{name}': {e}", exc_info=True)
            model.skipped["nodos"] += 1
            continue
        model.nodes.append(node)
        if node.x is None:
            model.nodes_without_coordinates += 1
    for name in list(wn.pipe_name_list) + list(wn.valve_name_list) + list(wn.pump_name_list):
        try:
            model.links.append(_link(wn, name, transform, with_coordinates, roughness_factor))
        except Exception as e:
            logger.error(f"Error leyendo enlace '{name}': {e}", exc_info=True)
            model.skipped["enlaces"] += 1
    for name in getattr(wn, "pattern_name_list", []):
        try:
            pattern = _pattern(wn, name)
        except Exception as e:
            logger.error(f"Error leyendo patron '{name}': {e}", exc_info=True)
            model.skipped["patrones"] += 1
            continue
        if pattern is not None:
            model.patterns.append(pattern)
    return model


def read_model(inp_path: str | Path, georeference: dict[str, Any] | None = None) -> NetworkModel:
    """
    Reads an ``.inp`` with the single ingestion service and returns the `NetworkModel`.

    ``georeference`` is the one stored in the network (``networks.georeference``); ``None`` =
    WGS84 (networks from before F25).
    """
    from api.services.ingestion.crs import transformer, usable_coordinates
    from api.services.ingestion.reader import read_inp
    from api.services.ingestion.sections import ids_with_coordinates
    from api.services.ingestion.sectors import sectors_from_tags

    parsed = read_inp(Path(inp_path).read_bytes())
    transform = transformer(georeference)
    with_coord = ids_with_coordinates(parsed.sectioned)
    # node_name_list is rebuilt on every access: a set avoids O(n²) (12,500 nodes: 30 s)
    names = set(parsed.wn.node_name_list)
    points = [tuple(parsed.wn.get_node(n).coordinates) for n in with_coord if n in names]
    if not usable_coordinates(points):
        transform = None
    return model_from_wntr(parsed.wn, transform, with_coord, sectors_from_tags(parsed.wn))


# ─── Etapa 2: persistencia (COPY binario + upsert) ──────────────────────────

_NODE_COLUMNS = (
    ("id", "text"),
    ("tipo", "text"),
    ("elevacion", "float8"),
    ("demanda_base", "float8"),
    ("demanda_patron", "text"),
    ("calidad_entrada", "float8"),
    ("x", "float8"),
    ("y", "float8"),
    ("sector", "text"),
    ("etiqueta", "text"),
)
_LINK_COLUMNS = (
    ("id", "text"),
    ("nodo_inicio", "text"),
    ("nodo_fin", "text"),
    ("longitud_m", "float8"),
    ("diametro_mm", "float8"),
    ("diametro_pulgadas", "float8"),
    ("material", "text"),
    ("rugosidad", "float8"),
    ("tipo", "text"),
    ("anio_instalacion", "integer"),
    ("wkt", "text"),
    ("tipo_valvula", "text"),
    ("estado_inicial", "text"),
    ("consigna", "float8"),
)


def _save_nodes(db: Session, network_id: int, model: NetworkModel) -> int:
    from api.core.bulk_copy import copy_rows, create_temp_table

    if not model.nodes:
        return 0
    create_temp_table(db, "_carga_nodos", _NODE_COLUMNS)
    copy_rows(
        db,
        "_carga_nodos",
        _NODE_COLUMNS,
        (
            (n.id, n.kind, n.elevation, n.base_demand_lps, n.pattern, n.initial_quality, n.x, n.y, n.sector, n.tag)
            for n in model.nodes
        ),
    )
    db.execute(
        text("""
        INSERT INTO nodes (id, network_id, type, elevation, base_demand, demand_pattern,
                           initial_quality, geom, is_active, sector, tag)
        SELECT id, :mun, tipo, elevacion, demanda_base, demanda_patron, calidad_entrada,
               ST_Transform(ST_SetSRID(ST_MakePoint(x, y), :srid), 4326), TRUE, sector, etiqueta
          FROM _carga_nodos
        ON CONFLICT (network_id, id) DO UPDATE SET
            type = EXCLUDED.type,
            elevation = EXCLUDED.elevation,
            base_demand = EXCLUDED.base_demand,
            demand_pattern = EXCLUDED.demand_pattern,
            initial_quality = EXCLUDED.initial_quality,
            geom = EXCLUDED.geom,
            sector = EXCLUDED.sector,
            tag = EXCLUDED.tag
    """),
        {"mun": network_id, "srid": model.srid},
    )
    return len(model.nodes)


def _save_links(db: Session, network_id: int, model: NetworkModel) -> int:
    from api.core.bulk_copy import copy_rows, create_temp_table

    if not model.links:
        return 0
    create_temp_table(db, "_carga_enlaces", _LINK_COLUMNS)
    copy_rows(
        db,
        "_carga_enlaces",
        _LINK_COLUMNS,
        (
            (
                e.id,
                e.start_node,
                e.end_node,
                e.length_m,
                e.diameter_mm,
                e.diameter_mm / 25.4 if e.diameter_mm is not None else None,
                e.material,
                e.roughness,
                e.kind,
                e.installation_year,
                e.wkt(),
                e.valve_type,
                e.initial_status,
                e.setpoint,
            )
            for e in model.links
        ),
    )
    # installation_year is only written when the pipe is created (as before F10b).
    db.execute(
        text("""
        INSERT INTO pipes (id, network_id, start_node, end_node, length_m, diameter_mm,
                              diameter_in, material, roughness, type, installation_year,
                              geom, status, is_active, valve_type, initial_status, setpoint)
        SELECT id, :mun, nodo_inicio, nodo_fin, longitud_m, diametro_mm, diametro_pulgadas,
               material, rugosidad, tipo, anio_instalacion,
               ST_Transform(ST_GeomFromText(wkt, :srid), 4326),
               'activo', TRUE, tipo_valvula, estado_inicial, consigna
          FROM _carga_enlaces
        ON CONFLICT (network_id, id) DO UPDATE SET
            start_node = EXCLUDED.start_node,
            end_node = EXCLUDED.end_node,
            length_m = EXCLUDED.length_m,
            diameter_mm = EXCLUDED.diameter_mm,
            diameter_in = EXCLUDED.diameter_in,
            material = EXCLUDED.material,
            roughness = EXCLUDED.roughness,
            type = EXCLUDED.type,
            geom = EXCLUDED.geom,
            valve_type = EXCLUDED.valve_type,
            initial_status = EXCLUDED.initial_status,
            setpoint = EXCLUDED.setpoint
    """),
        {"mun": network_id, "srid": model.srid},
    )
    return len(model.links)


def _save_patterns(db: Session, network_id: int, model: NetworkModel) -> int:
    # Few rows per network: one INSERT with a list of parameters is enough.
    if not model.patterns:
        return 0
    db.execute(
        text("""
        INSERT INTO demand_patterns (network_id, name, type, multipliers, is_active)
        VALUES (:mun, :nombre, 'residencial', CAST(:mult AS JSONB), TRUE)
        ON CONFLICT (network_id, name) DO UPDATE SET multipliers = EXCLUDED.multipliers
    """),
        [{"mun": network_id, "nombre": p.name, "mult": json.dumps(p.multipliers)} for p in model.patterns],
    )
    return len(model.patterns)


def _save_sectors(db: Session, network_id: int) -> int:
    """
    One polygon per ``[TAGS]`` sector in ``hydraulic_sectors`` (F27 step 0A).

    The polygon is the convex hull of the sector's nodes with a 30 m margin (always a polygon, even
    if the sector has one or two nodes). Sectors imported before that are no longer in the model
    become inactive.
    """
    db.execute(
        text("UPDATE hydraulic_sectors SET is_active = FALSE WHERE network_id = :mun AND origin = 'modelo'"),
        {"mun": network_id},
    )
    rows = db.execute(
        text("""
        INSERT INTO hydraulic_sectors (network_id, code, name, geom, nodes, origin, is_active)
        SELECT :mun, n.sector, n.sector,
               CASE WHEN COUNT(n.geom) > 0
                    THEN ST_Buffer(ST_ConvexHull(ST_Collect(n.geom))::geography, 30)::geometry
               END,
               COUNT(*), 'modelo', TRUE
          FROM nodes n
         WHERE n.network_id = :mun AND n.sector IS NOT NULL
         GROUP BY n.sector
        ON CONFLICT (network_id, code) WHERE code IS NOT NULL DO UPDATE SET
            geom = EXCLUDED.geom, nodes = EXCLUDED.nodes, origin = 'modelo', is_active = TRUE
        RETURNING id
    """),
        {"mun": network_id},
    ).fetchall()
    return len(rows)


def delete_network(db: Session, network_id: int) -> None:
    """Deletes nodes, pipes, patterns and results of a network (``recreate``)."""
    for table in ("simulation_results", "nodes", "pipes", "demand_patterns"):
        db.execute(text(f"DELETE FROM {table} WHERE network_id = :mun"), {"mun": network_id})


def persist_model(db: Session, network_id: int, model: NetworkModel, recreate: bool = False) -> dict[str, int]:
    """
    Stores the model in the network ``network_id`` within the transaction of ``db``.

    With ``recreate`` it first deletes what the network had. It does not commit.
    """
    if recreate:
        logger.warning("Eliminando datos existentes de la red %s...", network_id)
        delete_network(db, network_id)
    count_value = {
        "nodos": _save_nodes(db, network_id, model),
        "tuberias": _save_links(db, network_id, model),
        "patrones": _save_patterns(db, network_id, model),
    }
    count_value["sectores"] = _save_sectors(db, network_id)
    # New version of the network's tiles (F27 step 0A): the map adds it to the URL and Martin cannot return a tile of
    # the previous version.
    db.execute(
        text(
            "UPDATE networks SET tiles_version = substr(md5(random()::text || clock_timestamp()::text), 1, 12) "
            "WHERE id = :mun"
        ),
        {"mun": network_id},
    )
    # Up-to-date statistics for the planner (F25): with a freshly loaded network it estimated 1 row and the alerts
    # query of a 3,300-node network went from 0.2 s to 21 s (nested loop). ANALYZE does count the rows this transaction
    # has just inserted.
    db.execute(text("ANALYZE nodes"))
    db.execute(text("ANALYZE pipes"))
    logger.info(
        "Guardados: %s (omitidos al leer: %s)",
        count_value,
        model.skipped,
    )
    return count_value


# ─── Orchestration ──────────────────────────────────────────────────────────


@contextmanager
def _session(db: Session | None) -> Iterator[Session]:
    if db is not None:
        yield db
        return
    from api.core.database import task_session

    with task_session() as own:
        yield own


def import_network(
    inp_path: str, network_code: str, recreate: bool = False, db: Session | None = None
) -> dict[str, Any]:
    """
    Imports the ``.inp`` into the network ``network_code``.

    With ``db`` it writes in that session without committing; without it, it opens a task session
    that commits at the end or rolls back on any error.

    Returns:
        Dictionary with the counts, the time and the statistics of the model.
    """
    from api.services.networks import id_by_code

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info("INICIANDO IMPORTACION DE RED")
    logger.info(f"Red: {network_code}")
    logger.info(f"Archivo: {inp_path}")
    logger.info("=" * 60)

    validate_inp_file(Path(inp_path))

    with _session(db) as session:
        network_id = id_by_code(session, network_code)
        logger.info(f"Red ID: {network_id}")
        georeference = session.execute(
            text("SELECT georeference AS georreferencia FROM networks WHERE id = :m"), {"m": network_id}
        ).scalar()
        model = read_model(inp_path, georeference)
        logger.info(f"Estadisticas de red: {model.statistics}")
        count_value = persist_model(session, network_id, model, recreate=recreate)

    elapsed = (datetime.now() - start_time).total_seconds()
    result: dict[str, Any] = {
        "success": True,
        "red": network_code,
        "red_id": network_id,
        "nodos": count_value["nodos"],
        "tuberias": count_value["tuberias"],
        "patrones": count_value["patrones"],
        "nodos_sin_coordenadas": model.nodes_without_coordinates,
        "tiempo_segundos": round(elapsed, 2),
        "stats": model.statistics,
    }
    logger.info(
        "IMPORTACION COMPLETADA: nodos=%s tuberias=%s patrones=%s t=%.2fs",
        count_value["nodos"],
        count_value["tuberias"],
        count_value["patrones"],
        elapsed,
    )
    return result


def import_all() -> list[dict[str, Any]]:
    """Imports the active model of each active network, each one in its own transaction."""
    from api.core.database import task_session

    with task_session() as db:
        networks = [
            r[0] for r in db.execute(text("SELECT code AS codigo FROM networks WHERE is_active = TRUE ORDER BY id"))
        ]

    logger.info(f"Redes a importar: {networks}")

    results: list[dict[str, Any]] = []
    for network in networks:
        inp_path = get_default_inp_path(network)
        if not inp_path.exists():
            logger.warning(f"Archivo .inp no encontrado para {network}: {inp_path}")
            continue
        try:
            results.append(import_network(str(inp_path), network))
        except Exception as e:
            logger.error(f"Error importando {network}: {e}", exc_info=True)
            results.append({"red": network, "success": False, "error": str(e)})
    return results
