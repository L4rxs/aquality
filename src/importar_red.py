#!/usr/bin/env python3
"""
================================================================================
BlueMetrics - Script de Importacion de Red EPANET a PostgreSQL/PostGIS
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

import os
import sys
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Tuple

# Configuracion de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Cargar variables de entorno
def load_environment():
    """Carga las variables de entorno desde .env"""
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        from dotenv import load_dotenv
        load_dotenv(env_path)
        logger.info(f"Variables de entorno cargadas desde {env_path}")
    else:
        logger.warning(f"Archivo .env no encontrado en {env_path}")


def get_database_url() -> str:
    """Obtiene la URL de conexion a la base de datos"""
    db_url = os.getenv('DATABASE_URL_HOST') or os.getenv('DATABASE_URL')
    if not db_url:
        raise ValueError(
            "DATABASE_URL_HOST o DATABASE_URL no esta configurada. "
            "Verifica el archivo .env"
        )
    return db_url


def get_default_inp_path(municipio_codigo: str) -> Path:
    """Obtiene la ruta por defecto del archivo .inp"""
    script_dir = Path(__file__).parent.parent
    inp_path = script_dir / 'epanet' / 'modelos' / municipio_codigo / 'red_activa.inp'
    return inp_path


def get_municipio_id(conn, municipio_codigo: str) -> int:
    """
    Obtiene el ID del municipio por su codigo
    """
    cur = conn.cursor()
    cur.execute("SELECT id FROM municipios WHERE codigo = %s", (municipio_codigo,))
    row = cur.fetchone()
    cur.close()

    if not row:
        raise ValueError(
            f"Municipio '{municipio_codigo}' no encontrado en la base de datos. "
            f"Ejecuta primero el esquema SQL: psql -f sql/schema.sql"
        )

    return row[0]


def validate_inp_file(inp_path: Path) -> bool:
    """Valida que el archivo .inp sea valido"""
    if not inp_path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {inp_path}")

    if inp_path.stat().st_size == 0:
        raise ValueError(f"Archivo vacio: {inp_path}")

    # Verificar que tiene secciones EPANET basicas
    with open(inp_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read().upper()

    required_sections = ['[JUNCTIONS]', '[PIPES]']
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
    all_nodes = (
        list(wn.junction_name_list) +
        list(wn.reservoir_name_list) +
        list(wn.tank_name_list)
    )

    logger.info(f"Importando {len(all_nodes)} nodos...")

    for nombre in all_nodes:
        try:
            nodo = wn.get_node(nombre)
            x, y = nodo.coordinates

            # Determinar tipo de nodo
            tipo = type(nodo).__name__.lower()
            if tipo == 'junction':
                tipo = 'junction'
            elif tipo == 'reservoir':
                tipo = 'reservoir'
            elif tipo == 'tank':
                tipo = 'tank'
            else:
                tipo = 'junction'  # Por defecto

            # Obtener elevacion (valor por defecto si no existe)
            elevacion = getattr(nodo, 'elevation', 0) or 0

            # Obtener demanda base - CORRECCION WNTR 1.x
            # En WNTR 1.x, la demanda esta en demand_timeseries_list
            demanda = 0.0
            if hasattr(nodo, 'demand_timeseries_list'):
                if nodo.demand_timeseries_list and len(nodo.demand_timeseries_list) > 0:
                    # Convertir de m3/s a l/s
                    demanda = float(nodo.demand_timeseries_list[0].base_value) * 1000

            # Obtener patron de demanda si existe
            patron = None
            if hasattr(nodo, 'demand_timeseries_list'):
                if nodo.demand_timeseries_list and len(nodo.demand_timeseries_list) > 0:
                    if nodo.demand_timeseries_list[0].pattern_name:
                        patron = nodo.demand_timeseries_list[0].pattern_name

            # Calidad de entrada (cloro inicial)
            calidad = 1.0  # Valor por defecto
            if hasattr(nodo, 'initial_quality'):
                calidad = getattr(nodo, 'initial_quality', 1.0) or 1.0

            # Insertar o actualizar nodo
            cur.execute("""
                INSERT INTO nodos (
                    id, municipio_id, tipo, elevacion, demanda_base,
                    demanda_patron, calidad_entrada, geom, activo
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s,
                    ST_SetSRID(ST_MakePoint(%s, %s), 4326),
                    TRUE
                )
                ON CONFLICT (id) DO UPDATE SET
                    municipio_id = EXCLUDED.municipio_id,
                    tipo = EXCLUDED.tipo,
                    elevacion = EXCLUDED.elevacion,
                    demanda_base = EXCLUDED.demanda_base,
                    demanda_patron = EXCLUDED.demanda_patron,
                    calidad_entrada = EXCLUDED.calidad_entrada,
                    geom = EXCLUDED.geom
            """, (
                nombre, municipio_id, tipo, elevacion, demanda,
                patron, calidad, x, y
            ))

            nodos_importados += 1

        except Exception as e:
            logger.error(f"Error importando nodo '{nombre}': {e}")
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
    all_links = (
        list(wn.pipe_name_list) +
        list(wn.valve_name_list) +
        list(wn.pump_name_list)
    )

    logger.info(f"Importando {len(all_links)} tuberias/enlaces...")

    for nombre in all_links:
        try:
            link = wn.get_link(nombre)

            # Tipo de enlace
            link_type = type(link).__name__.lower()
            if link_type == 'pipe':
                tipo = 'pipe'
            elif link_type == 'valve':
                tipo = 'valve'
            elif link_type == 'pump':
                tipo = 'pump'
            else:
                tipo = 'pipe'  # Por defecto

            # Nodos de conexion
            nodo_inicio = link.start_node_name
            nodo_fin = link.end_node_name

            # Diametro - CORRECCION WNTR 1.x
            # El diametro esta en metros en WNTR, convertir a mm
            diametro_m = getattr(link, 'diameter', 0.1) or 0.1
            diametro_mm = diametro_m * 1000

            # Diametro en pulgadas
            diametro_pulgadas = diametro_mm / 25.4

            # Longitud
            longitud = getattr(link, 'length', 100) or 100

            # Rugosidad (Hazen-Williams C o Darcy-Weisbach)
            rugosidad = getattr(link, 'roughness', 120) or 120

            # Material
            material = getattr(link, 'material', None)

            # Año de instalacion (si existe)
            anio = getattr(link, 'year_installed', None)

            # Obtener coordenadas de nodos para crear linea
            n1 = wn.get_node(nodo_inicio)
            n2 = wn.get_node(nodo_fin)
            x1, y1 = n1.coordinates
            x2, y2 = n2.coordinates

            # Insertar o actualizar tuberia
            cur.execute("""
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
                ON CONFLICT (id) DO UPDATE SET
                    nodo_inicio = EXCLUDED.nodo_inicio,
                    nodo_fin = EXCLUDED.nodo_fin,
                    longitud_m = EXCLUDED.longitud_m,
                    diametro_mm = EXCLUDED.diametro_mm,
                    geom = EXCLUDED.geom
            """, (
                nombre, municipio_id, nodo_inicio, nodo_fin,
                longitud, diametro_mm, diametro_pulgadas,
                material, rugosidad, tipo, anio,
                x1, y1, x2, y2
            ))

            tuberias_importadas += 1

        except Exception as e:
            logger.error(f"Error importando enlace '{nombre}': {e}")
            tuberias_omitidas += 1
            continue

    cur.close()
    logger.info(f"Tuberias importadas: {tuberias_importadas}, omitidas: {tuberias_omitidas}")

    return tuberias_importadas


def import_patterns(wn, conn, municipio_id: int) -> int:
    """Importa los patrones de demanda del modelo WNTR"""
    cur = conn.cursor()
    patrones_importados = 0

    if not hasattr(wn, 'pattern_name_list'):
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
                multipliers_json = multipliers[:24] if len(multipliers) >= 24 else multipliers

                cur.execute("""
                    INSERT INTO patrones_demanda (
                        municipio_id, nombre, tipo, multipliers, activo
                    )
                    VALUES (%s, %s, 'residencial', %s, TRUE)
                    ON CONFLICT (municipio_id, nombre) DO UPDATE SET
                        multipliers = EXCLUDED.multipliers
                """, (municipio_id, nombre, multipliers_json))

                patrones_importados += 1

        except Exception as e:
            logger.error(f"Error importando patron '{nombre}': {e}")
            continue

    cur.close()
    logger.info(f"Patrones importados: {patrones_importados}")

    return patrones_importados


def get_network_stats(wn) -> dict:
    """Obtiene estadisticas basicas de la red"""
    return {
        'junctions': len(wn.junction_name_list),
        'reservoirs': len(wn.reservoir_name_list),
        'tanks': len(wn.tank_name_list),
        'pipes': len(wn.pipe_name_list),
        'valves': len(wn.valve_name_list),
        'pumps': len(wn.pump_name_list),
        'patterns': len(getattr(wn, 'pattern_name_list', [])),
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
    import wntr
    import psycopg2

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"INICIANDO IMPORTACION DE RED")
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
            cur.execute(
                "DELETE FROM resultados_simulacion WHERE municipio_id = %s",
                (municipio_id,)
            )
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
            'success': True,
            'municipio': municipio_codigo,
            'municipio_id': municipio_id,
            'nodos': nodos_count,
            'tuberias': tuberias_count,
            'patrones': patrones_count,
            'tiempo_segundos': round(elapsed, 2),
            'stats': stats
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
        logger.error(f"Error inesperado: {e}")
        raise

    finally:
        conn.close()
        logger.info("Conexion cerrada")


def import_all():
    """Importa todas las redes de todos los municipios"""
    import wntr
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
                logger.error(f"Error importando {muni}: {e}")
                results.append({'municipio': muni, 'success': False, 'error': str(e)})
        else:
            logger.warning(f"Archivo .inp no encontrado para {muni}: {inp_path}")

    return results


def main():
    """Funcion principal del script"""
    parser = argparse.ArgumentParser(
        description='Importa archivos .inp de EPANET a PostgreSQL/PostGIS',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
    # Importar municipio especifico
    python3 importar_red.py cerete

    # Importar y reemplazar datos existentes
    python3 importar_red.py cerete --recreate

    # Importar todos los municipios
    python3 importar_red.py --all

    # Especificar ruta personalizada
    python3 importar_red.py cerete --input /ruta/personalizada/red.inp
        """
    )

    parser.add_argument(
        'municipio',
        nargs='?',
        help='Codigo del municipio (cerete, cienaga_de_oro, sahagun, san_carlos)'
    )

    parser.add_argument(
        '--input', '-i',
        help='Ruta al archivo .inp (por defecto: epanet/modelos/{municipio}/red_activa.inp)'
    )

    parser.add_argument(
        '--recreate', '-r',
        action='store_true',
        help='Eliminar datos existentes antes de importar'
    )

    parser.add_argument(
        '--all', '-a',
        action='store_true',
        help='Importar todos los municipios activos'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Modo verbose (DEBUG)'
    )

    args = parser.parse_args()

    # Configurar logging
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Cargar entorno
    load_environment()

    # Ejecutar importacion
    if args.all:
        results = import_all()
        print("\n" + "=" * 60)
        print("RESUMEN DE IMPORTACIONES")
        print("=" * 60)
        for r in results:
            if r.get('success'):
                print(f"OK: {r['municipio']} - {r['nodos']} nodos, {r['tuberias']} tuberias")
            else:
                print(f"ERROR: {r['municipio']} - {r.get('error', 'Error desconocido')}")
        print("=" * 60)

    elif args.municipio:
        inp_path = args.input or str(get_default_inp_path(args.municipio))
        result = importar(inp_path, args.municipio, recreate=args.recreate)
        print(f"\nImportacion completada: {result['nodos']} nodos, {result['tuberias']} tuberias")

    else:
        parser.print_help()
        print("\nDebes especificar un municipio o usar --all")
        sys.exit(1)


if __name__ == '__main__':
    main()
