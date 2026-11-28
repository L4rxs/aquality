#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
================================================================================
Aquality - Script de Importacion de Red EPANET a PostgreSQL/PostGIS
================================================================================
MVP Base - Fase 0 "Core Digital Twin Local"

Este script importa los nodos y tuberias de un archivo .inp (EPANET) a la
base de datos PostgreSQL con PostGIS.

Uso:
    python3 importar_red.py cerete
    python3 importar_red.py cienaga_de_oro
    python3 importar_red.py --all

Requisitos:
    - Python 3.11+
    - WNTR 1.2.0
    - PostgreSQL 15+ con PostGIS 3.3
    - Archivo .env con DATABASE_URL_HOST configurado

================================================================================
"""

import logging
from datetime import datetime
from pathlib import Path

from core.config import ROOT_DIR, get_database_url
from db.database import get_municipio_id

# Configuracion de logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger(__name__)


def get_default_inp_path(municipio_codigo: str) -> Path:
    """Obtiene la ruta por defecto del archivo .inp"""
    inp_path = ROOT_DIR / "epanet" / "modelos" / municipio_codigo / "red_activa.inp"
    return inp_path


def validate_inp_file(inp_path: Path) -> bool:
    """Valida que el archivo .inp sea valido"""
    if not inp_path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {inp_path}")

    if inp_path.stat().st_size == 0:
        raise ValueError(f"Archivo vacio: {inp_path}")

    # Verificar que tiene secciones EPANET basicas
    with open(inp_path, encoding="utf-8", errors="ignore") as f:
        content = f.read().upper()

    required_sections = ["[JUNCTIONS]", "[PIPES]"]
    missing = [s for s in required_sections if s not in content]

    if missing:
        logger.warning(f"Secciones EPANET no encontradas: {missing}")
        return False

    return True


def import_nodos(wn, conn, municipio_id: int) -> int:
    """
    Importa los nodos (junctions, reservoirs, tanks) del modelo WNTR a PostGIS

    Correcciones WNTR 1.x:
    - demand_timeseries_list en lugar de base_demand
    - coordenadas en nodo.coordinates
    - getattr con valores por defecto
    """
    cur = conn.cursor()
    nodos_importados = 0
    nodos_omitidos = 0

    # Combinar todos los tipos de nodos
    all_nodes = list(wn.junction_name_list) + list(wn.reservoir_name_list) + list(wn.tank_name_list)

    logger.info(f"Importando {len(all_nodes)} nodos...")

    for nombre in all_nodes:
        try:
            nodo = wn.get_node(nombre)
            x, y = nodo.coordinates

            # Determinar tipo de nodo
            tipo = type(nodo).__name__.lower()
            if tipo == "junction":
                tipo = "junction"
            elif tipo == "reservoir":
                tipo = "reservoir"
            elif tipo == "tank":
                tipo = "tank"
            else:
                tipo = "junction"  # Por defecto

            # Obtener elevacion (valor por defecto si no existe)
            elevacion = getattr(nodo, "elevation", 0) or 0

            # Obtener demanda base - CORRECCION WNTR 1.x
            # En WNTR 1.x, la demanda esta en demand_timeseries_list
            demanda = 0.0
            if hasattr(nodo, "demand_timeseries_list"):
                if nodo.demand_timeseries_list and len(nodo.demand_timeseries_list) > 0:
                    # Convertir de m3/s a l/s
                    demanda = float(nodo.demand_timeseries_list[0].base_value) * 1000

            # Obtener patron de demanda si existe
            patron = None
            if hasattr(nodo, "demand_timeseries_list"):
                if nodo.demand_timeseries_list and len(nodo.demand_timeseries_list) > 0:
                    if nodo.demand_timeseries_list[0].pattern_name:
                        patron = nodo.demand_timeseries_list[0].pattern_name

            # Calidad de entrada (cloro inicial)
            calidad = 1.0  # Valor por defecto
            if hasattr(nodo, "initial_quality"):
                calidad = getattr(nodo, "initial_quality", 1.0) or 1.0

            # Insertar o actualizar nodo
            cur.execute(
                """
                INSERT INTO nodos (
                    id, municipio_id, tipo, elevacion, demanda_base,
                    demanda_patron, calidad_entrada, geom, activo
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326),
                    TRUE
                )
                ON CONFLICT (municipio_id, id) DO UPDATE SET
                    municipio_id = EXCLUDED.municipio_id,
                    tipo = EXCLUDED.tipo,
                    elevacion = EXCLUDED.elevacion,
                    demanda_base = EXCLUDED.demanda_base,
                    demanda_patron = EXCLUDED.demanda_patron,
                    calidad_entrada = EXCLUDED.calidad_entrada,
                    geom = EXCLUDED.geom
            """,
                (nombre, municipio_id, tipo, elevacion, demanda, patron, calidad, x, y),
            )

            nodos_importados += 1

        except Exception as e:
            logger.error(f"Error importando nodo '{nombre}': {e}", exc_info=True)
            nodos_omitidos += 1
            continue

    cur.close()
    logger.info(f"Nodos importados: {nodos_importados}, omitidos: {nodos_omitidos}")

    return nodos_importados


def import_tuberias(wn, conn, municipio_id: int) -> int:
    """
    Importa las tuberias (pipes, valves, pumps) del modelo WNTR a PostGIS

    Correcciones WNTR 1.x:
    - link.start_node_name / link.end_node_name
    - diameter en metros (convertir a mm)
    - length en metros
    """
    cur = conn.cursor()
    tuberias_importadas = 0
    tuberias_omitidas = 0

    # Combinar todos los tipos de enlaces
    all_links = list(wn.pipe_name_list) + list(wn.valve_name_list) + list(wn.pump_name_list)

    logger.info(f"Importando {len(all_links)} tuberias/enlaces...")

    for nombre in all_links:
        try:
            link = wn.get_link(nombre)

            # Tipo de enlace
            # link_type ('Pipe'|'Valve'|'Pump') es la categoria EPANET. Antes se
            # usaba el nombre de clase (PowerPump, HeadPump, PRValve...), que
            # nunca coincidia con 'pump'/'valve' y todo quedaba como 'pipe'.
            tipo = str(link.link_type).lower()
            if tipo not in ("pipe", "valve", "pump"):
                raise ValueError(f"Tipo de enlace desconocido: {link.link_type}")

            # Nodos de conexion
            nodo_inicio = link.start_node_name
            nodo_fin = link.end_node_name

            # Diametro - CORRECCION WNTR 1.x
            # El diametro esta en metros en WNTR, convertir a mm
            diametro_m = getattr(link, "diameter", 0.1) or 0.1
            diametro_mm = diametro_m * 1000

            # Diametro en pulgadas
            diametro_pulgadas = diametro_mm / 25.4

            # Longitud
            longitud = getattr(link, "length", 100) or 100

            # Rugosidad (Hazen-Williams C o Darcy-Weisbach)
            rugosidad = getattr(link, "roughness", 120) or 120

            # Material
            material = getattr(link, "material", None)

            # Año de instalacion (si existe)
            anio = getattr(link, "year_installed", None)

            # Obtener coordenadas de nodos para crear linea
            n1 = wn.get_node(nodo_inicio)
            n2 = wn.get_node(nodo_fin)
            x1, y1 = n1.coordinates
            x2, y2 = n2.coordinates

            # Insertar o actualizar tuberia
            cur.execute(
                """
                INSERT INTO tuberias (
                    id, municipio_id, nodo_inicio, nodo_fin,
                    longitud_m, diametro_mm, diametro_pulgadas,
                    material, rugosidad, tipo, anio_instalacion,
                    geom, estado, activo
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    ST_SetSRID(
                        ST_MakeLine(
                            ST_MakePoint(%s, %s),
                            ST_MakePoint(%s, %s)
                        ),
                        4326
                    ),
                    'activo', TRUE
                )
                ON CONFLICT (municipio_id, id) DO UPDATE SET
                    municipio_id = EXCLUDED.municipio_id,
                    nodo_inicio = EXCLUDED.nodo_inicio,
                    nodo_fin = EXCLUDED.nodo_fin,
                    longitud_m = EXCLUDED.longitud_m,
                    diametro_mm = EXCLUDED.diametro_mm,
                    diametro_pulgadas = EXCLUDED.diametro_pulgadas,
                    material = EXCLUDED.material,
                    rugosidad = EXCLUDED.rugosidad,
                    tipo = EXCLUDED.tipo,
                    geom = EXCLUDED.geom
            """,
                (
                    nombre,
                    municipio_id,
                    nodo_inicio,
                    nodo_fin,
                    longitud,
                    diametro_mm,
                    diametro_pulgadas,
                    material,
                    rugosidad,
                    tipo,
                    anio,
                    x1,
                    y1,
                    x2,
                    y2,
                ),
            )

            tuberias_importadas += 1

        except Exception as e:
            logger.error(f"Error importando enlace '{nombre}': {e}", exc_info=True)
            tuberias_omitidas += 1
            continue

    cur.close()
    logger.info(f"Tuberias importadas: {tuberias_importadas}, omitidas: {tuberias_omitidas}")

    return tuberias_importadas


def import_patterns(wn, conn, municipio_id: int) -> int:
    """Importa los patrones de demanda del modelo WNTR"""
    cur = conn.cursor()
    patrones_importados = 0

    if not hasattr(wn, "pattern_name_list"):
        logger.info("No se encontraron patrones de demanda")
        cur.close()
        return 0

    patterns = wn.pattern_name_list
    logger.info(f"Importando {len(patterns)} patrones de demanda...")

    for nombre in patterns:
        try:
            pattern = wn.get_pattern(nombre)
            multipliers = pattern.multipliers

            # Verificar que tiene 24 valores (o multi-step)
            if len(multipliers) > 0:
                # Tomar las primeras 24 horas o los que tenga
                multipliers_raw = multipliers[:24] if len(multipliers) >= 24 else multipliers

                # CORRECCION BUG #2: Convertir posibles np.ndarray a lista pura de floats para psycopg2
                if hasattr(multipliers_raw, "tolist"):
                    multipliers_raw = multipliers_raw.tolist()
                multipliers_json = [float(x) for x in list(multipliers_raw)]

                import json

                multipliers_json_str = json.dumps(multipliers_json)

                cur.execute(
                    """
                    INSERT INTO patrones_demanda (
                        municipio_id, nombre, tipo, multipliers, activo
                    )
                    VALUES (%s, %s, 'residencial', %s::jsonb, TRUE)
                    ON CONFLICT (municipio_id, nombre) DO UPDATE SET
                        multipliers = EXCLUDED.multipliers
                """,
                    (municipio_id, nombre, multipliers_json_str),
                )

                patrones_importados += 1

        except Exception as e:
            logger.error(f"Error importando patron '{nombre}': {e}", exc_info=True)
            continue

    cur.close()
    logger.info(f"Patrones importados: {patrones_importados}")

    return patrones_importados


def get_network_stats(wn) -> dict:
    """Obtiene estadisticas basicas de la red"""
    return {
        "junctions": len(wn.junction_name_list),
        "reservoirs": len(wn.reservoir_name_list),
        "tanks": len(wn.tank_name_list),
        "pipes": len(wn.pipe_name_list),
        "valves": len(wn.valve_name_list),
        "pumps": len(wn.pump_name_list),
        "patterns": len(getattr(wn, "pattern_name_list", [])),
    }


def importar(inp_path: str, municipio_codigo: str, recreate: bool = False) -> dict:
    """
    Funcion principal de importacion

    Args:
        inp_path: Ruta al archivo .inp
        municipio_codigo: Codigo del municipio (cerete, cienaga_de_oro, etc.)
        recreate: Si True, elimina los nodos existentes antes de importar

    Returns:
        Diccionario con estadisticas de importacion
    """
    import psycopg2
    import wntr

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info("INICIANDO IMPORTACION DE RED")
    logger.info(f"Municipio: {municipio_codigo}")
    logger.info(f"Archivo: {inp_path}")
    logger.info("=" * 60)

    # Validar archivo
    inp_file = Path(inp_path)
    validate_inp_file(inp_file)

    # Conectar a la base de datos
    db_url = get_database_url()
    logger.info(f"Conectando a: {db_url.split('@')[1] if '@' in db_url else 'localhost'}")

    conn = psycopg2.connect(db_url)
    conn.autocommit = False
    logger.info("Conexion a PostgreSQL establecida")

    try:
        # Obtener ID del municipio
        municipio_id = get_municipio_id(conn, municipio_codigo)
        logger.info(f"Municipio ID: {municipio_id}")

        # Opcional: limpiar datos existentes
        if recreate:
            logger.warning("Eliminando datos existentes del municipio...")
            cur = conn.cursor()
            cur.execute("DELETE FROM resultados_simulacion WHERE municipio_id = %s", (municipio_id,))
            cur.execute("DELETE FROM nodos WHERE municipio_id = %s", (municipio_id,))
            cur.execute("DELETE FROM tuberias WHERE municipio_id = %s", (municipio_id,))
            cur.execute("DELETE FROM patrones_demanda WHERE municipio_id = %s", (municipio_id,))
            cur.close()
            logger.info("Datos anteriores eliminados")

        # Cargar modelo WNTR
        logger.info("Cargando modelo EPANET con WNTR...")
        wn = wntr.network.WaterNetworkModel(inp_path)

        # Mostrar estadisticas de la red
        stats = get_network_stats(wn)
        logger.info(f"Estadisticas de red: {stats}")

        # Importar datos
        nodos_count = import_nodos(wn, conn, municipio_id)
        tuberias_count = import_tuberias(wn, conn, municipio_id)
        patrones_count = import_patterns(wn, conn, municipio_id)

        # Confirmar cambios
        conn.commit()
        logger.info("Transaccion confirmada")

        elapsed = (datetime.now() - start_time).total_seconds()

        result = {
            "success": True,
            "municipio": municipio_codigo,
            "municipio_id": municipio_id,
            "nodos": nodos_count,
            "tuberias": tuberias_count,
            "patrones": patrones_count,
            "tiempo_segundos": round(elapsed, 2),
            "stats": stats,
        }

        logger.info("=" * 60)
        logger.info("IMPORTACION COMPLETADA EXITOSAMENTE")
        logger.info(f"Nodos: {nodos_count}")
        logger.info(f"Tuberias: {tuberias_count}")
        logger.info(f"Patrones: {patrones_count}")
        logger.info(f"Tiempo: {elapsed:.2f} segundos")
        logger.info("=" * 60)

        return result

    except FileNotFoundError as e:
        conn.rollback()
        logger.error(f"Archivo no encontrado: {e}")
        raise

    except psycopg2.Error as e:
        conn.rollback()
        logger.error(f"Error de PostgreSQL: {e}")
        raise

    except Exception as e:
        conn.rollback()
        logger.error(f"Error inesperado: {e}", exc_info=True)
        raise

    finally:
        conn.close()
        logger.info("Conexion cerrada")


def import_all():
    """Importa todas las redes de todos los municipios"""
    import psycopg2

    db_url = get_database_url()
    conn = psycopg2.connect(db_url)
    cur = conn.cursor()
    cur.execute("SELECT codigo FROM municipios WHERE activo = TRUE ORDER BY id")
    municipios = [row[0] for row in cur.fetchall()]
    cur.close()
    conn.close()

    logger.info(f"Municipios a importar: {municipios}")

    results = []
    for muni in municipios:
        inp_path = get_default_inp_path(muni)
        if inp_path.exists():
            try:
                result = importar(str(inp_path), muni)
                results.append(result)
            except Exception as e:
                logger.error(f"Error importando {muni}: {e}", exc_info=True)
                results.append({"municipio": muni, "success": False, "error": str(e)})
        else:
            logger.warning(f"Archivo .inp no encontrado para {muni}: {inp_path}")

    return results
