#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Importación de una red EPANET (``.inp``) a PostgreSQL/PostGIS.

Dos etapas separadas (F10b) conectadas al servicio único de ingesta (F25):

1. **Lectura** (`leer_modelo`): el ``.inp`` se lee con
   `api.services.ingesta.lector.leer_inp` (codificación detectada, secciones
   no soportadas apartadas y declaradas) y se convierte en un `ModeloRed`. Las
   coordenadas se reproyectan a WGS84 con la georreferencia de la red
   (`api.services.ingesta.crs.transformador`): un EPSG del catálogo
   MAGNA-SIRGAS/WGS84, puntos de control o "sin coordenadas". Sin
   georreferencia (redes anteriores a F25) se leen como WGS84, como siempre.
2. **Persistencia** (`persistir_modelo`): ``COPY`` binario de psycopg 3 a
   tablas temporales y un *upsert* por tabla (`api.core.copia`). La geometría
   se arma en PostGIS con ``ST_Transform(ST_SetSRID(…, srid), 4326)``; los
   tramos conservan sus ``[VERTICES]``. Un nodo sin coordenadas queda con
   geometría nula (la red se simula pero no se dibuja).

Uso típico: ``importar(ruta_inp, codigo_red)`` (abre y confirma su propia
transacción) o ``importar(ruta_inp, codigo_red, db=sesion)`` (escribe en la
transacción de quien llama, sin confirmar).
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


# ─── Modelo intermedio (lo que F25 producirá desde el servicio de ingesta) ──


@dataclass(frozen=True)
class NodoModelo:
    """Unión, embalse o tanque, con sus coordenadas en el ``srid`` del modelo."""

    id: str
    tipo: str  # junction | reservoir | tank
    elevacion: float
    demanda_base_lps: float
    patron: str | None
    calidad_entrada: float
    x: float | None
    y: float | None
    sector: str | None = None  # etiqueta de sector de [TAGS] (paso 0A de F27)
    etiqueta: str | None = None  # etiqueta cruda de [TAGS] (F24a: hidrante, sensor, medidor…)


@dataclass(frozen=True)
class EnlaceModelo:
    """Tubería, válvula o bomba, con las coordenadas de sus dos extremos."""

    id: str
    tipo: str  # pipe | valve | pump
    nodo_inicio: str
    nodo_fin: str
    longitud_m: float | None  # None en válvulas y bombas: EPANET no define su longitud
    diametro_mm: float | None  # None en bombas: EPANET no define su diámetro
    rugosidad: float | None  # solo tuberías
    material: str | None
    anio_instalacion: int | None
    x1: float | None
    y1: float | None
    x2: float | None
    y2: float | None
    vertices: tuple[tuple[float, float], ...] = ()
    tipo_valvula: str | None = None  # PRV, PSV, PBV, FCV, TCV, GPV (F24a)
    estado_inicial: str | None = None  # abierta | cerrada | activa (F24a, de [STATUS])
    consigna: float | None = None  # ajuste de la válvula en unidades del modelo (F24a)

    def wkt(self) -> str | None:
        """Polilínea inicio → vértices → fin, o ``None`` si falta un extremo."""
        if self.x1 is None or self.y1 is None or self.x2 is None or self.y2 is None:
            return None
        puntos = [(self.x1, self.y1), *self.vertices, (self.x2, self.y2)]
        return "LINESTRING(" + ", ".join(f"{x!r} {y!r}" for x, y in puntos) + ")"


@dataclass(frozen=True)
class PatronModelo:
    """Patrón de demanda (hasta 24 multiplicadores)."""

    nombre: str
    multiplicadores: list[float]


@dataclass
class ModeloRed:
    """Red lista para guardar: lo que la lectura entrega a la persistencia."""

    nodos: list[NodoModelo] = field(default_factory=list)
    enlaces: list[EnlaceModelo] = field(default_factory=list)
    patrones: list[PatronModelo] = field(default_factory=list)
    srid: int = SRID_WGS84
    estadisticas: dict[str, int] = field(default_factory=dict)
    omitidos: dict[str, int] = field(default_factory=lambda: {"nodos": 0, "enlaces": 0, "patrones": 0})
    nodos_sin_coordenadas: int = 0


# ─── Utilidades ─────────────────────────────────────────────────────────────


def get_default_inp_path(red_codigo: str) -> Path:
    """Ruta local del modelo activo de la red (F11: ``ModelStore``; adopta ``red_activa.inp`` si no tiene versión)."""
    from api.tasks.modelo_activo import ruta_activa

    return ruta_activa(red_codigo)


def validate_inp_file(inp_path: Path) -> bool:
    """Comprueba que el archivo exista, no esté vacío y tenga las secciones básicas."""
    if not inp_path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {inp_path}")

    if inp_path.stat().st_size == 0:
        raise ValueError(f"Archivo vacio: {inp_path}")

    from api.services.ingesta.codificacion import decodificar

    content = decodificar(inp_path.read_bytes()).texto.upper()

    missing = [s for s in ("[JUNCTIONS]", "[PIPES]") if s not in content]
    if missing:
        logger.warning(f"Secciones EPANET no encontradas: {missing}")
        return False
    return True


def get_network_stats(wn: Any) -> dict[str, int]:
    """Conteo de elementos del modelo WNTR."""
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


Transformar = Callable[[float, float], tuple[float, float]]
# Rugosidad: WNTR guarda D-W en metros; la base la guarda en mm (numeric(10,4)
# no alcanza para 0,00015 m). H-W (C) y C-M (n de Manning) van tal cual.
_FACTOR_RUGOSIDAD = {"D-W": 1000.0}


def _demandas(nodo: Any) -> tuple[float, str | None]:
    """Suma de las demandas base (todas las categorías, en l/s) y el patrón de la primera."""
    serie = getattr(nodo, "demand_timeseries_list", None)
    if not serie or len(serie) == 0:
        return 0.0, None
    total = sum(float(d.base_value) for d in serie) * 1000  # WNTR en m3/s
    return total, (serie[0].pattern_name or None)


def _punto(
    coords: tuple[float, float], transformar: Transformar | None, tiene: bool
) -> tuple[float | None, float | None]:
    if transformar is None or not tiene:
        return None, None
    x, y = transformar(float(coords[0]), float(coords[1]))
    return x, y


_TIPOS_VALVULA = {"PRV", "PSV", "PBV", "FCV", "TCV", "GPV"}
_ESTADOS = {"OPEN": "abierta", "CLOSED": "cerrada", "ACTIVE": "activa"}


def _etiqueta(nodo: Any) -> str | None:
    """Etiqueta cruda de ``[TAGS]`` (F24a), recortada a la columna; ``None`` si no tiene."""
    tag = str(getattr(nodo, "tag", None) or "").strip()
    return tag[:64] or None


def _atributos_valvula(link: Any, tipo: str) -> tuple[str | None, str | None, float | None]:
    """Tipo, estado inicial y consigna de un enlace (F24a). Sin dato, ``None``: nunca un tipo inventado."""
    estado = _ESTADOS.get(str(getattr(link, "initial_status", "")).split(".")[-1].upper())
    if tipo != "valve":
        return None, estado, None
    tv = str(getattr(link, "valve_type", "") or "").upper()
    consigna = getattr(link, "initial_setting", None)
    try:
        consigna_f = float(consigna) if consigna is not None and tv != "GPV" else None
    except TypeError, ValueError:
        consigna_f = None
    return (tv if tv in _TIPOS_VALVULA else None), estado, consigna_f


def _medida(link: Any, atributo: str) -> float | None:
    """Medida positiva del enlace en unidades SI, o ``None`` si el modelo no la trae: nunca un valor asumido."""
    valor = getattr(link, atributo, None)
    return float(valor) if valor is not None and float(valor) > 0 else None


def _nodo(
    wn: Any, nombre: str, transformar: Transformar | None, tiene_coord: bool, sector: str | None = None
) -> NodoModelo:
    nodo = wn.get_node(nombre)
    tipo = type(nodo).__name__.lower()
    if tipo not in ("junction", "reservoir", "tank"):
        tipo = "junction"
    demanda, patron = _demandas(nodo)
    x, y = _punto(nodo.coordinates, transformar, tiene_coord)
    return NodoModelo(
        id=nombre,
        tipo=tipo,
        elevacion=float(getattr(nodo, "elevation", 0) or 0),
        demanda_base_lps=demanda,
        patron=patron,
        # S0 (P1-04): el valor del archivo; EPANET define 0 si [QUALITY] no trae el nodo (antes, 1.0)
        calidad_entrada=float(nodo.initial_quality or 0.0),
        x=x,
        y=y,
        sector=sector,
        etiqueta=_etiqueta(nodo),
    )


def _enlace(
    wn: Any, nombre: str, transformar: Transformar | None, con_coord: set[str] | None, factor_rug: float
) -> EnlaceModelo:
    link = wn.get_link(nombre)
    # link_type ('Pipe'|'Valve'|'Pump') es la categoría EPANET; el nombre de
    # clase (PowerPump, PRValve…) no sirve para eso.
    tipo = str(link.link_type).lower()
    if tipo not in ("pipe", "valve", "pump"):
        raise ValueError(f"Tipo de enlace desconocido: {link.link_type}")
    a, b = link.start_node_name, link.end_node_name
    x1, y1 = _punto(wn.get_node(a).coordinates, transformar, con_coord is None or a in con_coord)
    x2, y2 = _punto(wn.get_node(b).coordinates, transformar, con_coord is None or b in con_coord)
    vertices: tuple[tuple[float, float], ...] = ()
    if transformar is not None and x1 is not None and x2 is not None:
        vertices = tuple(transformar(float(v[0]), float(v[1])) for v in (getattr(link, "vertices", None) or []))
    diametro_m = _medida(link, "diameter")
    anio = getattr(link, "year_installed", None)
    rugosidad = _medida(link, "roughness")
    tipo_valvula, estado_inicial, consigna = _atributos_valvula(link, tipo)
    return EnlaceModelo(
        id=nombre,
        tipo=tipo,
        nodo_inicio=a,
        nodo_fin=b,
        longitud_m=_medida(link, "length"),
        diametro_mm=diametro_m * 1000 if diametro_m is not None else None,
        rugosidad=rugosidad * factor_rug if rugosidad is not None else None,
        material=getattr(link, "material", None),
        anio_instalacion=int(anio) if anio is not None else None,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        vertices=vertices,
        tipo_valvula=tipo_valvula,
        estado_inicial=estado_inicial,
        consigna=consigna,
    )


def _patron(wn: Any, nombre: str) -> PatronModelo | None:
    multiplicadores = wn.get_pattern(nombre).multipliers
    if len(multiplicadores) == 0:
        return None
    primeros = multiplicadores[:24]
    if hasattr(primeros, "tolist"):
        primeros = primeros.tolist()
    return PatronModelo(nombre=nombre, multiplicadores=[float(v) for v in primeros])


def modelo_desde_wntr(
    wn: Any,
    transformar: Transformar | None = None,
    con_coordenadas: set[str] | None = None,
    sectores: dict[str, str] | None = None,
) -> ModeloRed:
    """
    Convierte un modelo WNTR en `ModeloRed` con coordenadas WGS84.

    ``transformar`` lleva las coordenadas del modelo a (lon, lat); sin ella
    (red sin coordenadas) ningún elemento tiene geometría. ``con_coordenadas``
    son los nodos que tienen fila en ``[COORDINATES]`` (``None``: todos). Un
    elemento que no se puede leer se omite, se registra en el log y se cuenta
    en ``omitidos``. ``sectores`` asigna a cada nudo su sector de ``[TAGS]``.
    """
    sectores = sectores or {}
    if transformar is None and con_coordenadas is None:
        transformar = lambda x, y: (x, y)  # noqa: E731 - compatibilidad: coordenadas tal cual (WGS84)
    modelo = ModeloRed(estadisticas=get_network_stats(wn))
    factor_rug = _FACTOR_RUGOSIDAD.get(str(wn.options.hydraulic.headloss).upper(), 1.0)
    for nombre in list(wn.junction_name_list) + list(wn.reservoir_name_list) + list(wn.tank_name_list):
        try:
            nodo = _nodo(
                wn, nombre, transformar, con_coordenadas is None or nombre in con_coordenadas, sectores.get(nombre)
            )
        except Exception as e:
            logger.error(f"Error leyendo nodo '{nombre}': {e}", exc_info=True)
            modelo.omitidos["nodos"] += 1
            continue
        modelo.nodos.append(nodo)
        if nodo.x is None:
            modelo.nodos_sin_coordenadas += 1
    for nombre in list(wn.pipe_name_list) + list(wn.valve_name_list) + list(wn.pump_name_list):
        try:
            modelo.enlaces.append(_enlace(wn, nombre, transformar, con_coordenadas, factor_rug))
        except Exception as e:
            logger.error(f"Error leyendo enlace '{nombre}': {e}", exc_info=True)
            modelo.omitidos["enlaces"] += 1
    for nombre in getattr(wn, "pattern_name_list", []):
        try:
            patron = _patron(wn, nombre)
        except Exception as e:
            logger.error(f"Error leyendo patron '{nombre}': {e}", exc_info=True)
            modelo.omitidos["patrones"] += 1
            continue
        if patron is not None:
            modelo.patrones.append(patron)
    return modelo


def leer_modelo(inp_path: str | Path, georreferencia: dict[str, Any] | None = None) -> ModeloRed:
    """
    Lee un ``.inp`` con el servicio único de ingesta y devuelve el `ModeloRed`.

    ``georreferencia`` es la guardada en la red (``redes.georreferencia``);
    ``None`` = WGS84 (redes anteriores a F25).
    """
    from api.services.ingesta.crs import coordenadas_utiles, transformador
    from api.services.ingesta.lector import leer_inp
    from api.services.ingesta.secciones import ids_con_coordenadas
    from api.services.ingesta.sectores import sectores_de_tags

    leido = leer_inp(Path(inp_path).read_bytes())
    transformar = transformador(georreferencia)
    con_coord = ids_con_coordenadas(leido.seccionado)
    # node_name_list se arma de nuevo en cada acceso: un conjunto evita O(n²) (12 500 nudos: 30 s)
    nombres = set(leido.wn.node_name_list)
    puntos = [tuple(leido.wn.get_node(n).coordinates) for n in con_coord if n in nombres]
    if not coordenadas_utiles(puntos):
        transformar = None
    return modelo_desde_wntr(leido.wn, transformar, con_coord, sectores_de_tags(leido.wn))


# ─── Etapa 2: persistencia (COPY binario + upsert) ──────────────────────────

_COLUMNAS_NODOS = (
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
_COLUMNAS_ENLACES = (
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


def _guardar_nodos(db: Session, red_id: int, modelo: ModeloRed) -> int:
    from api.core.copia import copiar_filas, crear_tabla_temporal

    if not modelo.nodos:
        return 0
    crear_tabla_temporal(db, "_carga_nodos", _COLUMNAS_NODOS)
    copiar_filas(
        db,
        "_carga_nodos",
        _COLUMNAS_NODOS,
        (
            (n.id, n.tipo, n.elevacion, n.demanda_base_lps, n.patron, n.calidad_entrada, n.x, n.y, n.sector, n.etiqueta)
            for n in modelo.nodos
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
        {"mun": red_id, "srid": modelo.srid},
    )
    return len(modelo.nodos)


def _guardar_enlaces(db: Session, red_id: int, modelo: ModeloRed) -> int:
    from api.core.copia import copiar_filas, crear_tabla_temporal

    if not modelo.enlaces:
        return 0
    crear_tabla_temporal(db, "_carga_enlaces", _COLUMNAS_ENLACES)
    copiar_filas(
        db,
        "_carga_enlaces",
        _COLUMNAS_ENLACES,
        (
            (
                e.id,
                e.nodo_inicio,
                e.nodo_fin,
                e.longitud_m,
                e.diametro_mm,
                e.diametro_mm / 25.4 if e.diametro_mm is not None else None,
                e.material,
                e.rugosidad,
                e.tipo,
                e.anio_instalacion,
                e.wkt(),
                e.tipo_valvula,
                e.estado_inicial,
                e.consigna,
            )
            for e in modelo.enlaces
        ),
    )
    # anio_instalacion solo se escribe al crear la tubería (como antes de F10b).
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
        {"mun": red_id, "srid": modelo.srid},
    )
    return len(modelo.enlaces)


def _guardar_patrones(db: Session, red_id: int, modelo: ModeloRed) -> int:
    # Pocas filas por red: un INSERT con lista de parámetros basta.
    if not modelo.patrones:
        return 0
    db.execute(
        text("""
        INSERT INTO demand_patterns (network_id, name, type, multipliers, is_active)
        VALUES (:mun, :nombre, 'residencial', CAST(:mult AS JSONB), TRUE)
        ON CONFLICT (network_id, name) DO UPDATE SET multipliers = EXCLUDED.multipliers
    """),
        [{"mun": red_id, "nombre": p.nombre, "mult": json.dumps(p.multiplicadores)} for p in modelo.patrones],
    )
    return len(modelo.patrones)


def _guardar_sectores(db: Session, red_id: int) -> int:
    """
    Un polígono por sector de ``[TAGS]`` en ``hydraulic_sectors`` (paso 0A de F27).

    El polígono es la envolvente convexa de los nudos del sector con un margen
    de 30 m (siempre un polígono, aunque el sector tenga uno o dos nudos). Los
    sectores importados antes que ya no están en el modelo quedan inactivos.
    """
    db.execute(
        text("UPDATE hydraulic_sectors SET is_active = FALSE WHERE network_id = :mun AND origin = 'modelo'"),
        {"mun": red_id},
    )
    filas = db.execute(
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
        {"mun": red_id},
    ).fetchall()
    return len(filas)


def borrar_red(db: Session, red_id: int) -> None:
    """Borra nodos, tuberías, patrones y resultados de una red (``recreate``)."""
    for tabla in ("simulation_results", "nodes", "pipes", "demand_patterns"):
        db.execute(text(f"DELETE FROM {tabla} WHERE network_id = :mun"), {"mun": red_id})


def persistir_modelo(db: Session, red_id: int, modelo: ModeloRed, recreate: bool = False) -> dict[str, int]:
    """
    Guarda el modelo en la red ``red_id`` dentro de la transacción de ``db``.

    Con ``recreate`` borra antes lo que la red tenía. No confirma.
    """
    if recreate:
        logger.warning("Eliminando datos existentes de la red %s...", red_id)
        borrar_red(db, red_id)
    conteo = {
        "nodos": _guardar_nodos(db, red_id, modelo),
        "tuberias": _guardar_enlaces(db, red_id, modelo),
        "patrones": _guardar_patrones(db, red_id, modelo),
    }
    conteo["sectores"] = _guardar_sectores(db, red_id)
    # Versión nueva de las teselas de la red (paso 0A de F27): el mapa la agrega
    # a la URL y Martin no puede devolver una tesela de la versión anterior.
    db.execute(
        text(
            "UPDATE networks SET tiles_version = substr(md5(random()::text || clock_timestamp()::text), 1, 12) "
            "WHERE id = :mun"
        ),
        {"mun": red_id},
    )
    # Estadísticas al día para el planificador (F25): con una red recién
    # cargada estimaba 1 fila y la consulta de alertas de una red de 3 300
    # nudos pasaba de 0,2 s a 21 s (bucle anidado). ANALYZE sí cuenta las filas
    # que esta transacción acaba de insertar.
    db.execute(text("ANALYZE nodes"))
    db.execute(text("ANALYZE pipes"))
    logger.info(
        "Guardados: %s (omitidos al leer: %s)",
        conteo,
        modelo.omitidos,
    )
    return conteo


# ─── Orquestación ───────────────────────────────────────────────────────────


@contextmanager
def _sesion(db: Session | None) -> Iterator[Session]:
    if db is not None:
        yield db
        return
    from api.core.database import sesion_de_tarea

    with sesion_de_tarea() as propia:
        yield propia


def importar(inp_path: str, red_codigo: str, recreate: bool = False, db: Session | None = None) -> dict[str, Any]:
    """
    Importa el ``.inp`` en la red ``red_codigo``.

    Con ``db`` escribe en esa sesión sin confirmar; sin ella abre una sesión
    de tarea que confirma al terminar o revierte ante cualquier error.

    Returns:
        Diccionario con los conteos, el tiempo y las estadísticas del modelo.
    """
    from api.services.redes import id_por_codigo

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info("INICIANDO IMPORTACION DE RED")
    logger.info(f"Red: {red_codigo}")
    logger.info(f"Archivo: {inp_path}")
    logger.info("=" * 60)

    validate_inp_file(Path(inp_path))

    with _sesion(db) as sesion:
        red_id = id_por_codigo(sesion, red_codigo)
        logger.info(f"Red ID: {red_id}")
        georreferencia = sesion.execute(
            text("SELECT georeference AS georreferencia FROM networks WHERE id = :m"), {"m": red_id}
        ).scalar()
        modelo = leer_modelo(inp_path, georreferencia)
        logger.info(f"Estadisticas de red: {modelo.estadisticas}")
        conteo = persistir_modelo(sesion, red_id, modelo, recreate=recreate)

    elapsed = (datetime.now() - start_time).total_seconds()
    result: dict[str, Any] = {
        "success": True,
        "red": red_codigo,
        "red_id": red_id,
        "nodos": conteo["nodos"],
        "tuberias": conteo["tuberias"],
        "patrones": conteo["patrones"],
        "nodos_sin_coordenadas": modelo.nodos_sin_coordenadas,
        "tiempo_segundos": round(elapsed, 2),
        "stats": modelo.estadisticas,
    }
    logger.info(
        "IMPORTACION COMPLETADA: nodos=%s tuberias=%s patrones=%s t=%.2fs",
        conteo["nodos"],
        conteo["tuberias"],
        conteo["patrones"],
        elapsed,
    )
    return result


def import_all() -> list[dict[str, Any]]:
    """Importa el modelo activo de cada red activa, cada una en su propia transacción."""
    from api.core.database import sesion_de_tarea

    with sesion_de_tarea() as db:
        redes = [
            r[0] for r in db.execute(text("SELECT code AS codigo FROM networks WHERE is_active = TRUE ORDER BY id"))
        ]

    logger.info(f"Redes a importar: {redes}")

    results: list[dict[str, Any]] = []
    for muni in redes:
        inp_path = get_default_inp_path(muni)
        if not inp_path.exists():
            logger.warning(f"Archivo .inp no encontrado para {muni}: {inp_path}")
            continue
        try:
            results.append(importar(str(inp_path), muni))
        except Exception as e:
            logger.error(f"Error importando {muni}: {e}", exc_info=True)
            results.append({"red": muni, "success": False, "error": str(e)})
    return results
