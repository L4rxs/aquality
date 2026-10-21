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


from src.core.config import get_database_url, ROOT_DIR
from src.db.database import get_municipio_id

def get_default_inp_path(municipio_codigo: str) -> Path:
    """Obtiene la ruta por defecto del archivo .inp"""
    inp_path = ROOT_DIR / 'epanet' / 'modelos' / municipio_codigo / 'red_activa.inp'
    return inp_path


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


COL_TZ = timezone(timedelta(hours=-5))


def run_simulation(
    inp_path: str,
    duration_hours: int = 24,
    start_time: Optional[datetime] = None,
    demand_overrides: Optional[Dict[str, List[float]]] = None,
) -> Dict[str, Any]:
    """
    Corre una simulacion EPANET con WNTR

    Args:
        inp_path: Ruta al archivo .inp
        duration_hours: Duracion de la simulacion en horas
        start_time: Hora real (COL) del primer paso. Alinea los patrones de
            demanda con la hora del dia; sin esto cada corrida arranca en la
            hora 0 del patron sin importar la hora real.
        demand_overrides: {junction_id: [demanda L/s por hora]} que reemplaza
            la demanda del .inp en las primeras len(lista) horas (pronostico).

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

    if start_time is not None:
        wn.options.time.pattern_start = start_time.astimezone(COL_TZ).hour * 3600

    if demand_overrides:
        aplicados = _apply_demand_overrides(wn, demand_overrides, duration_hours)
        logger.info(f"Demanda pronosticada aplicada a {aplicados} nodos")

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


def _pattern_multiplier(wn: Any, pattern: Any, hour: int) -> float:
    """Multiplicador de un patron en la hora `hour` de la corrida (respeta pattern_start)."""
    if pattern is None:
        default_name = wn.options.hydraulic.pattern
        pattern = wn.get_pattern(default_name) if default_name in wn.pattern_name_list else None
    if pattern is None or len(pattern.multipliers) == 0:
        return 1.0
    t = hour * 3600 + wn.options.time.pattern_start
    idx = int(t // wn.options.time.pattern_timestep) % len(pattern.multipliers)
    return float(pattern.multipliers[idx])


def _apply_demand_overrides(wn: Any, overrides: Dict[str, List[float]], duration_hours: int) -> int:
    """
    Reemplaza la demanda de los junctions con la serie pronosticada (L/s).

    Cada junction recibe un patron propio de `duration_hours` pasos: las
    primeras horas con la prediccion y el resto con su demanda original del
    .inp, asi el horizonte del modelo IA (24h) no recorta el pronostico.
    """
    if wn.options.time.pattern_timestep != 3600:
        logger.warning(
            "pattern_timestep=%ss != 3600s: se omite la demanda pronosticada",
            wn.options.time.pattern_timestep,
        )
        return 0

    start_h = int(wn.options.time.pattern_start // 3600)
    multiplier = wn.options.hydraulic.demand_multiplier or 1.0
    aplicados = 0

    for nodo_id, serie_ls in overrides.items():
        if nodo_id not in wn.junction_name_list or not serie_ls:
            continue
        junction = wn.get_node(nodo_id)

        demanda_m3s = []
        for hour in range(duration_hours):
            if hour < len(serie_ls):
                demanda_m3s.append(max(0.0, float(serie_ls[hour])) / 1000.0 / multiplier)
            else:
                demanda_m3s.append(sum(
                    ts.base_value * _pattern_multiplier(wn, ts.pattern, hour)
                    for ts in junction.demand_timeseries_list
                ))

        # EPANET indexa el patron con (t + pattern_start): rotar para que el
        # paso 0 de la corrida lea demanda_m3s[0].
        rotado = [0.0] * duration_hours
        for hour, valor in enumerate(demanda_m3s):
            rotado[(hour + start_h) % duration_hours] = valor

        pattern_name = f"pron_{nodo_id}"
        if pattern_name in wn.pattern_name_list:
            wn.remove_pattern(pattern_name)
        wn.add_pattern(pattern_name, rotado)
        junction.demand_timeseries_list.clear()
        junction.add_demand(base=1.0, pattern_name=pattern_name)
        aplicados += 1

    return aplicados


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
                ON CONFLICT (municipio_id, nodo_id, timestamp) DO NOTHING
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
    Verifica y crea alertas para nodos con presion fuera de rango.
    Escanea las 24 horas del dia de simulacion, no solo el timestamp base.
    """
    cur = conn.cursor()
    alertas_creadas = 0
    fin_dia = timestamp + timedelta(hours=24)

    # Anti-inundacion: desactivar las alertas de presion vigentes de este
    # municipio antes de generar el lote actual. Sin esto cada simulacion
    # (incluido el beat horario) sumaba un lote nuevo y el conteo crecia
    # sin control (850 activas acumuladas). El historico se conserva.
    cur.execute("""
        UPDATE alertas SET activa = FALSE
        WHERE municipio_id = %s AND activa = TRUE
          AND tipo IN ('presion_baja', 'presion_alta')
    """, (municipio_id,))

    # Presion baja (< 10 mca) — revisar cualquier hora del dia simulado
    umbral = 10
    cur.execute("""
        INSERT INTO alertas
        (municipio_id, nodo_id, tipo, severidad, umbral_utilizado,
         valor_actual, descripcion)
        SELECT DISTINCT ON (nodo_id)
            %s, nodo_id, 'presion_baja', 'warning', %s,
            presion,
            'Presion baja en nodo ' || nodo_id || ': ' || ROUND(MIN(presion)::numeric, 2) || ' mca'
        FROM resultados_simulacion
        WHERE municipio_id = %s
          AND timestamp >= %s
          AND timestamp < %s
          AND presion < %s
          AND presion IS NOT NULL
        GROUP BY nodo_id, presion
        ORDER BY nodo_id, presion ASC
    """, (municipio_id, umbral, municipio_id, timestamp, fin_dia, umbral))

    alertas_creadas += cur.rowcount

    # Presion alta (> 70 mca) — revisar cualquier hora del dia simulado
    umbral_alta = 70
    cur.execute("""
        INSERT INTO alertas
        (municipio_id, nodo_id, tipo, severidad, umbral_utilizado,
         valor_actual, descripcion)
        SELECT DISTINCT ON (nodo_id)
            %s, nodo_id, 'presion_alta', 'critical', %s,
            presion,
            'Presion ALTA en nodo ' || nodo_id || ': ' || ROUND(MAX(presion)::numeric, 2) || ' mca'
        FROM resultados_simulacion
        WHERE municipio_id = %s
          AND timestamp >= %s
          AND timestamp < %s
          AND presion > %s
          AND presion IS NOT NULL
        GROUP BY nodo_id, presion
        ORDER BY nodo_id, presion DESC
    """, (municipio_id, umbral_alta, municipio_id, timestamp, fin_dia, umbral_alta))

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
        # Ventana movil al pasado: termina en la ultima hora completa, nunca en
        # futuro (anclar a "hoy 00:00" con duraciones >24h generaba timestamps
        # futuros y el timeline mostraba "hace -120 min"). El futuro vive en
        # pronosticos_red (simulate_forecast), no en el historico.
        timestamp = (datetime.now(COL_TZ) - timedelta(hours=duration_hours)).replace(
            minute=0, second=0, microsecond=0
        )
        logger.info(f"Timestamp base de simulacion: {timestamp.isoformat()}")

        sim_result = run_simulation(str(inp_path), duration_hours, start_time=timestamp)
        wn = sim_result['wn']
        results = sim_result['results']

        if not test_mode:
            simulacion_id = create_simulation_record(
                conn, muni_id, timestamp, duration_hours,
                str(inp_path), len(wn.junction_name_list)
            )
        else:
            simulacion_id = 0

        total_registros = 0

        for hour in range(duration_hours):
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


def proxima_hora() -> datetime:
    """Proxima hora completa en hora de Colombia (inicio de un pronostico)."""
    return (datetime.now(COL_TZ) + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)


def simulate_forecast(
    municipio_id: int,
    horas: int = 168,
    demand_overrides: Optional[Dict[str, List[float]]] = None,
    inicio: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Pronostico hidraulico: corre EPANET desde `inicio` (por defecto la proxima
    hora completa) hacia el futuro y reemplaza el pronostico vigente del
    municipio en pronosticos_red.

    demand_overrides trae la demanda prevista por N-HiTS (L/s por hora desde
    `inicio`) para los nodos que la tengan; el resto usa el patron del .inp.
    """
    import psycopg2
    from psycopg2.extras import execute_values

    conn = psycopg2.connect(get_database_url())
    try:
        cur = conn.cursor()
        cur.execute("SELECT codigo FROM municipios WHERE id = %s", (municipio_id,))
        row = cur.fetchone()
        if not row:
            return {'success': False, 'municipio_id': municipio_id, 'error': 'Municipio no encontrado'}

        inp_path = get_default_inp_path(row[0])
        if not inp_path.exists():
            return {'success': False, 'municipio_id': municipio_id, 'error': f'Archivo no encontrado: {inp_path}'}

        inicio = inicio or proxima_hora()
        overrides = demand_overrides or {}
        sim_result = run_simulation(str(inp_path), horas, start_time=inicio, demand_overrides=overrides)
        wn, results = sim_result['wn'], sim_result['results']

        filas = []
        for hour in range(horas):
            ts = inicio + timedelta(hours=hour)
            for r in extract_results(results, wn, hour):
                serie = overrides.get(r['nodo_id'])
                fuente = 'nhits' if serie and hour < len(serie) else 'patron'
                filas.append((municipio_id, r['nodo_id'], ts, r['presion'], r['demanda'], fuente))

        cur.execute("DELETE FROM pronosticos_red WHERE municipio_id = %s", (municipio_id,))
        execute_values(cur, """
            INSERT INTO pronosticos_red
                (municipio_id, nodo_id, timestamp, presion, demanda, fuente_demanda)
            VALUES %s
        """, filas, page_size=5000)
        conn.commit()

        nodos_nhits = sum(1 for n in overrides if n in wn.junction_name_list)
        logger.info(
            f"Pronostico municipio {municipio_id}: {len(filas)} registros, "
            f"{horas}h desde {inicio.isoformat()}, {nodos_nhits} nodos con N-HiTS"
        )
        return {
            'success': True,
            'municipio_id': municipio_id,
            'inicio': inicio.isoformat(),
            'horas': horas,
            'registros': len(filas),
            'nodos_nhits': nodos_nhits,
        }
    except Exception as e:
        conn.rollback()
        logger.error(f"Error en pronostico municipio {municipio_id}: {e}")
        return {'success': False, 'municipio_id': municipio_id, 'error': str(e)}
    finally:
        conn.close()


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


