#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Importación de una red EPANET (``.inp``) a PostgreSQL/PostGIS.

Desde F10b el importador tiene dos etapas separadas:

1. **Lectura** (`leer_modelo`): el ``.inp`` se carga con WNTR y se convierte a
   un `ModeloRed` (nodos, enlaces y patrones en estructuras propias, sin
   base de datos). **Aquí se conecta F25:** el servicio único de ingesta
   (detección de codificación, unidades y CRS, diagnóstico e informe previo)
   producirá el mismo `ModeloRed`, con ``srid`` = sistema de referencia de las
   coordenadas. En F10b la lectura es la de siempre: coordenadas tal como
   vienen, declaradas en WGS84 (EPSG:4326).
2. **Persistencia** (`persistir_modelo`): ``COPY`` binario de psycopg 3 a
   tablas temporales y un *upsert* por tabla (`api.core.copia`), sobre la
   sesión única de SQLAlchemy. La geometría se arma en PostGIS con
   ``ST_Transform(ST_SetSRID(…, srid), 4326)``: con ``srid`` = 4326 es la de
   siempre, y F25 solo tendrá que informar el SRID real.

Uso típico: ``importar(ruta_inp, codigo_red)`` (abre y confirma su propia
transacción) o ``importar(ruta_inp, codigo_red, db=sesion)`` (escribe en la
transacción de quien llama, sin confirmar).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from core.config import ROOT_DIR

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
    x: float
    y: float


@dataclass(frozen=True)
class EnlaceModelo:
    """Tubería, válvula o bomba, con las coordenadas de sus dos extremos."""

    id: str
    tipo: str  # pipe | valve | pump
    nodo_inicio: str
    nodo_fin: str
    longitud_m: float
    diametro_mm: float
    rugosidad: float
    material: str | None
    anio_instalacion: int | None
    x1: float
    y1: float
    x2: float
    y2: float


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


# ─── Utilidades ─────────────────────────────────────────────────────────────


def get_default_inp_path(municipio_codigo: str) -> Path:
    """Ruta del modelo activo de una red (``epanet/modelos/<código>/red_activa.inp``)."""
    return ROOT_DIR / "epanet" / "modelos" / municipio_codigo / "red_activa.inp"


def validate_inp_file(inp_path: Path) -> bool:
    """Comprueba que el archivo exista, no esté vacío y tenga las secciones básicas."""
    if not inp_path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {inp_path}")

    if inp_path.stat().st_size == 0:
        raise ValueError(f"Archivo vacio: {inp_path}")

    # La detección de codificación llega con F25; aquí solo se buscan secciones.
    with open(inp_path, encoding="utf-8", errors="ignore") as f:
        content = f.read().upper()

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


def _primera_demanda(nodo: Any) -> Any | None:
    serie = getattr(nodo, "demand_timeseries_list", None)
    return serie[0] if serie and len(serie) > 0 else None


def _nodo(wn: Any, nombre: str) -> NodoModelo:
    nodo = wn.get_node(nombre)
    x, y = nodo.coordinates
    tipo = type(nodo).__name__.lower()
    if tipo not in ("junction", "reservoir", "tank"):
        tipo = "junction"
    demanda = _primera_demanda(nodo)
    return NodoModelo(
        id=nombre,
        tipo=tipo,
        elevacion=float(getattr(nodo, "elevation", 0) or 0),
        # WNTR guarda la demanda en m3/s; la base en l/s
        demanda_base_lps=float(demanda.base_value) * 1000 if demanda is not None else 0.0,
        patron=(demanda.pattern_name or None) if demanda is not None else None,
        calidad_entrada=float(getattr(nodo, "initial_quality", 1.0) or 1.0),
        x=float(x),
        y=float(y),
    )


def _enlace(wn: Any, nombre: str) -> EnlaceModelo:
    link = wn.get_link(nombre)
    # link_type ('Pipe'|'Valve'|'Pump') es la categoría EPANET; el nombre de
    # clase (PowerPump, PRValve…) no sirve para eso.
    tipo = str(link.link_type).lower()
    if tipo not in ("pipe", "valve", "pump"):
        raise ValueError(f"Tipo de enlace desconocido: {link.link_type}")
    x1, y1 = wn.get_node(link.start_node_name).coordinates
    x2, y2 = wn.get_node(link.end_node_name).coordinates
    diametro_m = getattr(link, "diameter", 0.1) or 0.1  # WNTR en metros
    anio = getattr(link, "year_installed", None)
    return EnlaceModelo(
        id=nombre,
        tipo=tipo,
        nodo_inicio=link.start_node_name,
        nodo_fin=link.end_node_name,
        longitud_m=float(getattr(link, "length", 100) or 100),
        diametro_mm=float(diametro_m) * 1000,
        rugosidad=float(getattr(link, "roughness", 120) or 120),
        material=getattr(link, "material", None),
        anio_instalacion=int(anio) if anio is not None else None,
        x1=float(x1),
        y1=float(y1),
        x2=float(x2),
        y2=float(y2),
    )


def _patron(wn: Any, nombre: str) -> PatronModelo | None:
    multiplicadores = wn.get_pattern(nombre).multipliers
    if len(multiplicadores) == 0:
        return None
    primeros = multiplicadores[:24]
    if hasattr(primeros, "tolist"):
        primeros = primeros.tolist()
    return PatronModelo(nombre=nombre, multiplicadores=[float(v) for v in primeros])


def modelo_desde_wntr(wn: Any) -> ModeloRed:
    """
    Convierte un modelo WNTR en `ModeloRed`.

    Un elemento que no se puede leer (p. ej. sin coordenadas) se omite, se
    registra en el log y se cuenta en ``omitidos``, como antes de F10b.
    """
    modelo = ModeloRed(estadisticas=get_network_stats(wn))
    for nombre in list(wn.junction_name_list) + list(wn.reservoir_name_list) + list(wn.tank_name_list):
        try:
            modelo.nodos.append(_nodo(wn, nombre))
        except Exception as e:
            logger.error(f"Error leyendo nodo '{nombre}': {e}", exc_info=True)
            modelo.omitidos["nodos"] += 1
    for nombre in list(wn.pipe_name_list) + list(wn.valve_name_list) + list(wn.pump_name_list):
        try:
            modelo.enlaces.append(_enlace(wn, nombre))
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


def leer_modelo(inp_path: str | Path) -> ModeloRed:
    """
    Lee un ``.inp`` y devuelve el `ModeloRed` a guardar.

    Punto de conexión de F25: el servicio único de ingesta reemplazará esta
    lectura (codificación, unidades, CRS e informe previo) y entregará el
    mismo `ModeloRed`.
    """
    import wntr

    wn = wntr.network.WaterNetworkModel(str(inp_path))
    return modelo_desde_wntr(wn)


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
    ("x1", "float8"),
    ("y1", "float8"),
    ("x2", "float8"),
    ("y2", "float8"),
)


def _guardar_nodos(db: Session, municipio_id: int, modelo: ModeloRed) -> int:
    from api.core.copia import copiar_filas, crear_tabla_temporal

    if not modelo.nodos:
        return 0
    crear_tabla_temporal(db, "_carga_nodos", _COLUMNAS_NODOS)
    copiar_filas(
        db,
        "_carga_nodos",
        _COLUMNAS_NODOS,
        ((n.id, n.tipo, n.elevacion, n.demanda_base_lps, n.patron, n.calidad_entrada, n.x, n.y) for n in modelo.nodos),
    )
    db.execute(
        text("""
        INSERT INTO nodos (id, municipio_id, tipo, elevacion, demanda_base, demanda_patron,
                           calidad_entrada, geom, activo)
        SELECT id, :mun, tipo, elevacion, demanda_base, demanda_patron, calidad_entrada,
               ST_Transform(ST_SetSRID(ST_MakePoint(x, y), :srid), 4326), TRUE
          FROM _carga_nodos
        ON CONFLICT (municipio_id, id) DO UPDATE SET
            tipo = EXCLUDED.tipo,
            elevacion = EXCLUDED.elevacion,
            demanda_base = EXCLUDED.demanda_base,
            demanda_patron = EXCLUDED.demanda_patron,
            calidad_entrada = EXCLUDED.calidad_entrada,
            geom = EXCLUDED.geom
    """),
        {"mun": municipio_id, "srid": modelo.srid},
    )
    return len(modelo.nodos)


def _guardar_enlaces(db: Session, municipio_id: int, modelo: ModeloRed) -> int:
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
                e.diametro_mm / 25.4,
                e.material,
                e.rugosidad,
                e.tipo,
                e.anio_instalacion,
                e.x1,
                e.y1,
                e.x2,
                e.y2,
            )
            for e in modelo.enlaces
        ),
    )
    # anio_instalacion solo se escribe al crear la tubería (como antes de F10b).
    db.execute(
        text("""
        INSERT INTO tuberias (id, municipio_id, nodo_inicio, nodo_fin, longitud_m, diametro_mm,
                              diametro_pulgadas, material, rugosidad, tipo, anio_instalacion,
                              geom, estado, activo)
        SELECT id, :mun, nodo_inicio, nodo_fin, longitud_m, diametro_mm, diametro_pulgadas,
               material, rugosidad, tipo, anio_instalacion,
               ST_Transform(
                   ST_SetSRID(ST_MakeLine(ST_MakePoint(x1, y1), ST_MakePoint(x2, y2)), :srid), 4326
               ),
               'activo', TRUE
          FROM _carga_enlaces
        ON CONFLICT (municipio_id, id) DO UPDATE SET
            nodo_inicio = EXCLUDED.nodo_inicio,
            nodo_fin = EXCLUDED.nodo_fin,
            longitud_m = EXCLUDED.longitud_m,
            diametro_mm = EXCLUDED.diametro_mm,
            diametro_pulgadas = EXCLUDED.diametro_pulgadas,
            material = EXCLUDED.material,
            rugosidad = EXCLUDED.rugosidad,
            tipo = EXCLUDED.tipo,
            geom = EXCLUDED.geom
    """),
        {"mun": municipio_id, "srid": modelo.srid},
    )
    return len(modelo.enlaces)


def _guardar_patrones(db: Session, municipio_id: int, modelo: ModeloRed) -> int:
    # Pocas filas por red: un INSERT con lista de parámetros basta.
    if not modelo.patrones:
        return 0
    db.execute(
        text("""
        INSERT INTO patrones_demanda (municipio_id, nombre, tipo, multipliers, activo)
        VALUES (:mun, :nombre, 'residencial', CAST(:mult AS JSONB), TRUE)
        ON CONFLICT (municipio_id, nombre) DO UPDATE SET multipliers = EXCLUDED.multipliers
    """),
        [{"mun": municipio_id, "nombre": p.nombre, "mult": json.dumps(p.multiplicadores)} for p in modelo.patrones],
    )
    return len(modelo.patrones)


def borrar_red(db: Session, municipio_id: int) -> None:
    """Borra nodos, tuberías, patrones y resultados de una red (``recreate``)."""
    for tabla in ("resultados_simulacion", "nodos", "tuberias", "patrones_demanda"):
        db.execute(text(f"DELETE FROM {tabla} WHERE municipio_id = :mun"), {"mun": municipio_id})


def persistir_modelo(db: Session, municipio_id: int, modelo: ModeloRed, recreate: bool = False) -> dict[str, int]:
    """
    Guarda el modelo en la red ``municipio_id`` dentro de la transacción de ``db``.

    Con ``recreate`` borra antes lo que la red tenía. No confirma.
    """
    if recreate:
        logger.warning("Eliminando datos existentes del municipio %s...", municipio_id)
        borrar_red(db, municipio_id)
    conteo = {
        "nodos": _guardar_nodos(db, municipio_id, modelo),
        "tuberias": _guardar_enlaces(db, municipio_id, modelo),
        "patrones": _guardar_patrones(db, municipio_id, modelo),
    }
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


def importar(inp_path: str, municipio_codigo: str, recreate: bool = False, db: Session | None = None) -> dict[str, Any]:
    """
    Importa el ``.inp`` en la red ``municipio_codigo``.

    Con ``db`` escribe en esa sesión sin confirmar; sin ella abre una sesión
    de tarea que confirma al terminar o revierte ante cualquier error.

    Returns:
        Diccionario con los conteos, el tiempo y las estadísticas del modelo.
    """
    from api.services.municipios import id_por_codigo

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info("INICIANDO IMPORTACION DE RED")
    logger.info(f"Municipio: {municipio_codigo}")
    logger.info(f"Archivo: {inp_path}")
    logger.info("=" * 60)

    validate_inp_file(Path(inp_path))

    with _sesion(db) as sesion:
        municipio_id = id_por_codigo(sesion, municipio_codigo)
        logger.info(f"Municipio ID: {municipio_id}")
        modelo = leer_modelo(inp_path)
        logger.info(f"Estadisticas de red: {modelo.estadisticas}")
        conteo = persistir_modelo(sesion, municipio_id, modelo, recreate=recreate)

    elapsed = (datetime.now() - start_time).total_seconds()
    result: dict[str, Any] = {
        "success": True,
        "municipio": municipio_codigo,
        "municipio_id": municipio_id,
        "nodos": conteo["nodos"],
        "tuberias": conteo["tuberias"],
        "patrones": conteo["patrones"],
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
        municipios = [r[0] for r in db.execute(text("SELECT codigo FROM municipios WHERE activo = TRUE ORDER BY id"))]

    logger.info(f"Municipios a importar: {municipios}")

    results: list[dict[str, Any]] = []
    for muni in municipios:
        inp_path = get_default_inp_path(muni)
        if not inp_path.exists():
            logger.warning(f"Archivo .inp no encontrado para {muni}: {inp_path}")
            continue
        try:
            results.append(importar(str(inp_path), muni))
        except Exception as e:
            logger.error(f"Error importando {muni}: {e}", exc_info=True)
            results.append({"municipio": muni, "success": False, "error": str(e)})
    return results
