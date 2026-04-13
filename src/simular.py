#!/usr/bin/env python3
"""
================================================================================
BlueMetrics - Script de Simulacion Hidraulica con WNTR
================================================================================
MVP Base - Fase 0 "Core Digital Twin Local"

Este script corre simulaciones EPANET usando WNTR y guarda los resultados
en PostgreSQL para su visualizacion en Grafana.

Uso:
    python3 simular.py cerete              # Un municipio especifico
    python3 simular.py todos              # Todos los municipios
    python3 simular.py cerete --test      # Simulacion de prueba (sin guardar)
    python3 simular.py cerete --hours 24  # Simulacion de 24 horas

================================================================================
"""

import os
import sys
import logging
import argparse
from pathlib import Path
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
import json

# Configuracion de logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


def load_environment():
    """Carga las variables de entorno desde .env"""
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        from dotenv import load_dotenv
        load_dotenv(env_path)
        logger.info(f"Variables de entorno cargadas desde {env_path}")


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


def get_municipio_id(conn, municipio_codigo: str) -> Optional[int]:
    """Obtiene el ID del municipio por su codigo"""
    cur = conn.cursor()
    cur.execute("SELECT id FROM municipios WHERE codigo = %s", (municipio_codigo,))
    row = cur.fetchone()
    cur.close()
    return row[0] if row else None


def get_all_active_municipalities(conn) -> List[Dict[str, Any]]:
    """Obtiene lista de municipios activos"""
    cur = conn.cursor()
    cur.execute("""
        SELECT id, codigo, nombre
        FROM municipios
        WHERE activo = TRUE
        ORDER BY id
    """)
    results = [{'id': row[0], 'codigo': row[1], 'nombre': row[2]} for row in cur.fetchall()]
    cur.close()
    return results


def run_simulation(inp_path: str, duration_hours: int = 24) -> Dict[str, Any]:
    """
    Corre una simulacion EPANET con WNTR

    Args:
        inp_path: Ruta al archivo .inp
        duration_hours: Duracion de la simulacion en horas

    Returns:
        Diccionario con los resultados de la simulacion
    """
    import wntr

    logger.info(f"Cargando modelo desde: {inp_path}")
    wn = wntr.network.WaterNetworkModel(inp_path)

    # Configurar duracion de simulacion
    simulation_duration = duration_hours * 3600  # Convertir a segundos
    wn.options.time.duration = simulation_duration

    # Configurar timestep (1 hora = 3600 segundos)
    wn.options.time.hydraulic_timestep = 3600
    wn.options.time.report_timestep = 3600

    logger.info(f"Duracion de simulacion: {duration_hours} horas")

    # Correccion WNTR 1.x: usar EpanetSimulator
    sim = wntr.sim.EpanetSimulator(wn)
    results = sim.run_sim()

    logger.info("Simulacion completada exitosamente")

    return {
        'success': True,
        'wn': wn,
        'results': results,
        'duration_hours': duration_hours
    }


def extract_results(results: Any, wn: Any, hour: int) -> List[Dict[str, Any]]:
    """
    Extrae los resultados de un timestep especifico

    Args:
        results: Objeto de resultados de WNTR
        wn: Modelo de red
        hour: Hora a extraer (0-23)

    Returns:
        Lista de diccionarios con resultados por nodo
    """
    registros = []

    try:
        presiones = results.node['pressure']
        demandas = results.node['demand']

        # Iterar sobre todos los nodos
        for nodo_id in presiones.columns:
            try:
                presion = float(presiones.iloc[hour][nodo_id])
            except:
                presion = 0.0

            try:
                demanda = float(demandas.iloc[hour][nodo_id]) * 1000  # m3/s -> l/s
            except:
                demanda = 0.0

            registro = {
                'nodo_id': nodo_id,
                'presion': presion,
                'demanda': demanda,
                'calidad': None,
                'edad_agua': None
            }

            registros.append(registro)

    except Exception as e:
        logger.error(f"Error extrayendo resultados: {e}")

    return registros


def save_results_to_db(
    conn,
    municipio_id: int,
    simulacion_id: int,
    timestamp: datetime,
    registros: List[Dict[str, Any]]
) -> int:
    """
    Guarda los resultados de simulacion en la base de datos
    """
    cur = conn.cursor()
    saved = 0

    for r in registros:
        try:
            cur.execute("""
                INSERT INTO resultados_simulacion
                (municipio_id, nodo_id, simulacion_id, timestamp,
                 presion, demanda, calidad, edad_agua)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                municipio_id, r['nodo_id'], simulacion_id, timestamp,
                r['presion'], r['demanda'], r['calidad'], r['edad_agua']
            ))
            saved += 1
        except Exception as e:
            logger.debug(f"Error insertando registro para {r['nodo_id']}: {e}")
            continue

    conn.commit()
    cur.close()
    return saved


def create_simulation_record(
    conn,
    municipio_id: int,
    timestamp: datetime,
    duration_hours: int,
    inp_path: str,
    nodos_simulados: int,
    estado: str = 'completada',
    error_mensaje: str = None
) -> int:
    """Crea un registro de simulacion en la base de datos"""
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO simulaciones
        (municipio_id, timestamp, duracion_horas, archivo_inp, nodos_simulados,
         estado, error_mensaje, parametros)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """, (
        municipio_id,
        timestamp,
        duration_hours,
        inp_path,
        nodos_simulados,
        estado,
        error_mensaje,
        json.dumps({'engine': 'WNTR 1.2.0', 'version': '1.2.0'})
    ))

    simulacion_id = cur.fetchone()[0]
    conn.commit()
    cur.close()

    return simulacion_id


def check_alertas(conn, municipio_id: int, timestamp: datetime) -> int:
    """
    Verifica y crea alertas para nodos con presion fuera de rango
    """
    cur = conn.cursor()
    alertas_creadas = 0

    # Presion baja (< 10 mca)
    umbral = 10
    cur.execute("""
        INSERT INTO alertas
        (municipio_id, nodo_id, tipo, severidad, umbral_utilizado,
         valor_actual, descripcion)
        SELECT
            %s, nodo_id, 'presion_baja', 'warning', %s,
            presion,
            'Presion baja en nodo ' || nodo_id || ': ' || ROUND(presion::numeric, 2) || ' mca'
        FROM resultados_simulacion
        WHERE municipio_id = %s
          AND timestamp = %s
          AND presion < %s
          AND presion IS NOT NULL
    """, (municipio_id, umbral, municipio_id, timestamp, umbral))

    alertas_creadas += cur.rowcount

    # Presion alta (> 70 mca)
    umbral_alta = 70
    cur.execute("""
        INSERT INTO alertas
        (municipio_id, nodo_id, tipo, severidad, umbral_utilizado,
         valor_actual, descripcion)
        SELECT
            %s, nodo_id, 'presion_alta', 'critical', %s,
            presion,
            'Presion ALTA en nodo ' || nodo_id || ': ' || ROUND(presion::numeric, 2) || ' mca'
        FROM resultados_simulacion
        WHERE municipio_id = %s
          AND timestamp = %s
          AND presion > %s
          AND presion IS NOT NULL
    """, (municipio_id, umbral_alta, municipio_id, timestamp, umbral_alta))

    alertas_creadas += cur.rowcount
    conn.commit()
    cur.close()

    if alertas_creadas > 0:
        logger.warning(f"Alertas creadas: {alertas_creadas}")

    return alertas_creadas


def simulate_municipio(
    municipio_codigo: str,
    duration_hours: int = 24,
    test_mode: bool = False
) -> Dict[str, Any]:
    """
    Corre simulacion para un municipio especifico
    """
    import wntr
    import psycopg2

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"SIMULACION PARA: {municipio_codigo}")
    logger.info(f"Duracion: {duration_hours} horas")
    logger.info(f"Modo test: {test_mode}")
    logger.info("=" * 60)

    inp_path = get_default_inp_path(municipio_codigo)

    if not inp_path.exists():
        logger.warning(f"Archivo .inp no encontrado: {inp_path}")
        return {
            'success': False,
            'municipio': municipio_codigo,
            'error': f'Archivo no encontrado: {inp_path}'
        }

    # Conectar a la base de datos
    if not test_mode:
        db_url = get_database_url()
        conn = psycopg2.connect(db_url)
        conn.autocommit = False

        muni_id = get_municipio_id(conn, municipio_codigo)
        if not muni_id:
            conn.close()
            return {
                'success': False,
                'municipio': municipio_codigo,
                'error': f'Municipio no encontrado: {municipio_codigo}'
            }
    else:
        conn = None
        muni_id = 1

    try:
        sim_result = run_simulation(str(inp_path), duration_hours)
        wn = sim_result['wn']
        results = sim_result['results']

        timestamp = datetime.now(timezone.utc)

        if not test_mode:
            simulacion_id = create_simulation_record(
                conn, muni_id, timestamp, duration_hours,
                str(inp_path), len(wn.junction_name_list)
            )
        else:
            simulacion_id = 0

        total_registros = 0

        for hour in range(min(duration_hours, 24)):
            registros = extract_results(results, wn, hour)

            if not test_mode and registros:
                saved = save_results_to_db(
                    conn, muni_id, simulacion_id,
                    timestamp + timedelta(hours=hour),
                    registros
                )
                total_registros += saved

        alertas = 0
        if not test_mode:
            alertas = check_alertas(conn, muni_id, timestamp)

        elapsed = (datetime.now() - start_time).total_seconds()

        result = {
            'success': True,
            'municipio': municipio_codigo,
            'municipio_id': muni_id,
            'nodos': len(wn.junction_name_list),
            'registros': total_registros,
            'alertas': alertas,
            'duracion': duration_hours,
            'tiempo_segundos': round(elapsed, 2),
            'test_mode': test_mode
        }

        if not test_mode:
            conn.commit()

        logger.info("=" * 60)
        logger.info("SIMULACION COMPLETADA")
        logger.info(f"Nodos: {result['nodos']}")
        logger.info(f"Registros: {result['registros']}")
        logger.info(f"Alertas: {result['alertas']}")
        logger.info(f"Tiempo: {elapsed:.2f} segundos")
        logger.info("=" * 60)

        return result

    except Exception as e:
        logger.error(f"Error en simulacion: {e}")

        if conn:
            conn.rollback()

        return {
            'success': False,
            'municipio': municipio_codigo,
            'error': str(e)
        }

    finally:
        if conn:
            conn.close()
            logger.info("Conexion a base de datos cerrada")


def simulate_all(duration_hours: int = 24, test_mode: bool = False) -> List[Dict[str, Any]]:
    """Corre simulaciones para todos los municipios activos"""
    import psycopg2

    db_url = get_database_url()
    conn = psycopg2.connect(db_url)

    municipios = get_all_active_municipalities(conn)
    conn.close()

    logger.info(f"Municipios a simular: {len(municipios)}")

    results = []
    for muni in municipios:
        try:
            result = simulate_municipio(
                muni['codigo'],
                duration_hours=duration_hours,
                test_mode=test_mode
            )
            results.append(result)
        except Exception as e:
            logger.error(f"Error simulando {muni['codigo']}: {e}")
            results.append({
                'success': False,
                'municipio': muni['codigo'],
                'error': str(e)
            })

    return results


def main():
    """Funcion principal del script"""
    parser = argparse.ArgumentParser(
        description='Corre simulaciones EPANET con WNTR y guarda en PostgreSQL',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
    python3 simular.py cerete              # Un municipio
    python3 simular.py todos              # Todos los municipios
    python3 simular.py cerete --test      # Sin guardar en BD
    python3 simular.py cerete --hours 24  # 24 horas
        """
    )

    parser.add_argument(
        'municipio',
        nargs='?',
        help='Codigo del municipio (cerete, cienaga_de_oro, sahagun, san_carlos, todos)'
    )

    parser.add_argument(
        '--hours', '-H',
        type=int,
        default=24,
        help='Duracion de simulacion en horas (default: 24)'
    )

    parser.add_argument(
        '--test', '-t',
        action='store_true',
        help='Modo test: corre simulacion sin guardar en BD'
    )

    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Modo verbose (DEBUG)'
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    load_environment()

    if args.municipio == 'todos' or args.municipio is None:
        results = simulate_all(
            duration_hours=args.hours,
            test_mode=args.test
        )

        print("\n" + "=" * 60)
        print("RESUMEN DE SIMULACIONES")
        print("=" * 60)
        for r in results:
            if r.get('success'):
                print(f"OK: {r['municipio']} - {r['nodos']} nodos, "
                      f"{r['registros']} registros, {r['tiempo_segundos']}s")
            else:
                print(f"ERROR: {r['municipio']} - {r.get('error', 'Error desconocido')}")
        print("=" * 60)

    elif args.municipio:
        result = simulate_municipio(
            args.municipio,
            duration_hours=args.hours,
            test_mode=args.test
        )

        if result['success']:
            print(f"\nSimulacion completada:")
            print(f"  Nodos: {result['nodos']}")
            print(f"  Registros: {result['registros']}")
            print(f"  Alertas: {result['alertas']}")
            print(f"  Tiempo: {result['tiempo_segundos']}s")
        else:
            print(f"\nError: {result.get('error', 'Error desconocido')}")
            sys.exit(1)

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == '__main__':
    main()
