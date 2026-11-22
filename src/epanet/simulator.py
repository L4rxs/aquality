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


# Zona horaria operativa: los patrones de demanda EPANET (hora 0 = 00:00)
# se interpretan en hora local de Colombia.
COL_TZ = timezone(timedelta(hours=-5))


class SimulationError(RuntimeError):
    """Fallo real de simulacion. Se propaga para que Celery lo registre y reintente."""


def calcular_ventana(now: datetime, duration_hours: int = 24) -> Dict[str, Any]:
    """
    Calcula la ventana movil de resultados alineada con el reloj del patron.

    La ventana termina en la ultima hora completa (nunca en futuro) y cubre
    `duration_hours` horas: [base, base + duration_hours).

    Para que la hora h del patron EPANET corresponda a la hora h del reloj,
    la simulacion arranca a las 00:00 del dia de `base` y se extiende
    `offset_horas + duration_hours` horas. Asi el valor guardado para las
    07:00 es el de la hora pico 07:00 del patron, no el de una hora arbitraria.

    Returns:
        dict con: base (datetime aware), epoch (00:00 del dia de base),
        offset_horas (horas entre epoch y base), duracion_sim_horas.
    """
    if now.tzinfo is None:
        raise ValueError("now debe tener zona horaria")
    now_local = now.astimezone(COL_TZ)
    fin = now_local.replace(minute=0, second=0, microsecond=0)
    base = fin - timedelta(hours=duration_hours)
    epoch = base.replace(hour=0)
    offset_horas = int((base - epoch).total_seconds() // 3600)
    return {
        "base": base,
        "epoch": epoch,
        "offset_horas": offset_horas,
        "duracion_sim_horas": offset_horas + duration_hours,
    }


def run_simulation(inp_path: str, duration_hours: int = 24) -> Dict[str, Any]:
    """
    Corre una simulacion EPANET con WNTR (periodo extendido, paso de 1 h).

    Args:
        inp_path: Ruta al archivo .inp
        duration_hours: Duracion total a simular desde t=0 (00:00 del patron)

    Returns:
        Diccionario con el modelo y los resultados de WNTR.
    """
    import tempfile
    import wntr

    logger.info(f"Cargando modelo desde: {inp_path}")
    wn = wntr.network.WaterNetworkModel(inp_path)

    wn.options.time.duration = duration_hours * 3600
    wn.options.time.hydraulic_timestep = 3600
    wn.options.time.report_timestep = 3600

    logger.info(f"Duracion de simulacion: {duration_hours} horas")

    # Archivos temporales de EPANET aislados por ejecucion (por defecto WNTR
    # escribe temp.inp/.rpt/.bin en el CWD y dos workers se pisarian).
    with tempfile.TemporaryDirectory(prefix="aq_sim_") as tmpdir:
        sim = wntr.sim.EpanetSimulator(wn)
        results = sim.run_sim(file_prefix=os.path.join(tmpdir, "sim"))

    logger.info("Simulacion completada exitosamente")

    return {
        'success': True,
        'wn': wn,
        'results': results,
        'duration_hours': duration_hours
    }


def extract_results(results: Any, wn: Any, hour: int) -> List[Dict[str, Any]]:
    """
    Extrae los resultados de la hora `hour` (desde t=0) de la simulacion.

    Lanza SimulationError si la hora no existe en los resultados: preferimos
    un fallo visible a guardar ceros silenciosos.
    """
    presiones = results.node['pressure']
    demandas = results.node['demand']
    t = hour * 3600

    if t not in presiones.index:
        raise SimulationError(
            f"La hora {hour} (t={t}s) no existe en los resultados de la simulacion"
        )

    fila_p = presiones.loc[t]
    fila_d = demandas.loc[t]

    registros = []
    for nodo_id in presiones.columns:
        registros.append({
            'nodo_id': nodo_id,
            'presion': float(fila_p[nodo_id]),
            'demanda': float(fila_d[nodo_id]) * 1000,  # m3/s -> l/s
            'calidad': None,
            'edad_agua': None,
        })
    return registros


def save_results_to_db(
    conn,
    municipio_id: int,
    simulacion_id: int,
    timestamp: datetime,
    registros: List[Dict[str, Any]]
) -> int:
    """
    Guarda (UPSERT) los resultados de una hora en resultados_simulacion.

    ON CONFLICT DO UPDATE: la simulacion mas reciente prevalece. Antes se usaba
    DO NOTHING, que descartaba 23 de cada 24 horas y dejaba la serie aplanada
    con el valor de la ultima hora del patron (auditoria R1).

    Los errores NO se silencian: se propagan y la transaccion se revierte.
    """
    from psycopg2.extras import execute_values

    if not registros:
        return 0

    filas = [
        (municipio_id, r['nodo_id'], simulacion_id, timestamp,
         r['presion'], r['demanda'], r['calidad'], r['edad_agua'])
        for r in registros
    ]
    cur = conn.cursor()
    try:
        execute_values(cur, """
            INSERT INTO resultados_simulacion
            (municipio_id, nodo_id, simulacion_id, timestamp,
             presion, demanda, calidad, edad_agua)
            VALUES %s
            ON CONFLICT (municipio_id, nodo_id, timestamp) DO UPDATE SET
                simulacion_id = EXCLUDED.simulacion_id,
                presion = EXCLUDED.presion,
                demanda = EXCLUDED.demanda
        """, filas, page_size=1000)
    finally:
        cur.close()
    return len(filas)


def create_simulation_record(
    conn,
    municipio_id: int,
    timestamp: datetime,
    duration_hours: int,
    inp_path: str,
    nodos_simulados: int,
    estado: str = 'completada',
    error_mensaje: str = None,
    engine_version: str = 'desconocida',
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
        json.dumps({'engine': f'WNTR {engine_version}', 'version': engine_version})
    ))

    simulacion_id = cur.fetchone()[0]
    # Sin commit aqui: el registro y sus resultados se confirman juntos en
    # simulate_municipio (si falla la escritura no queda una simulacion
    # 'completada' sin datos).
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
    test_mode: bool = False,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Corre la simulacion de un municipio y persiste la ventana movil de 24 h.

    Raises:
        SimulationError: si falta el .inp, el municipio o falla WNTR/BD.
            Ya no se devuelve {'success': False}: Celery debe ver el fallo
            para marcar FAILURE y reintentar (auditoria R5).
    """
    import psycopg2
    import wntr

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"SIMULACION PARA: {municipio_codigo}")
    logger.info(f"Duracion: {duration_hours} horas | Modo test: {test_mode}")
    logger.info("=" * 60)

    inp_path = get_default_inp_path(municipio_codigo)
    if not inp_path.exists():
        raise SimulationError(f"Archivo .inp no encontrado: {inp_path}")

    ventana = calcular_ventana(now or datetime.now(COL_TZ), duration_hours)
    base = ventana["base"]
    offset = ventana["offset_horas"]
    logger.info(
        f"Ventana: {base.isoformat()} +{duration_hours}h "
        f"(simulacion desde 00:00, offset {offset}h)"
    )

    conn = None
    try:
        if not test_mode:
            conn = psycopg2.connect(get_database_url())
            conn.autocommit = False
            try:
                muni_id = get_municipio_id(conn, municipio_codigo)
            except ValueError as e:
                raise SimulationError(str(e)) from e
        else:
            muni_id = 1

        sim_result = run_simulation(str(inp_path), ventana["duracion_sim_horas"])
        wn = sim_result['wn']
        results = sim_result['results']

        simulacion_id = 0
        if not test_mode:
            simulacion_id = create_simulation_record(
                conn, muni_id, base, duration_hours,
                str(inp_path), len(wn.junction_name_list),
                engine_version=wntr.__version__,
            )

        total_registros = 0
        for h in range(duration_hours):
            registros = extract_results(results, wn, offset + h)
            if not test_mode:
                total_registros += save_results_to_db(
                    conn, muni_id, simulacion_id, base + timedelta(hours=h), registros
                )

        alertas = 0
        if not test_mode:
            alertas = check_alertas(conn, muni_id, base)
            conn.commit()

        elapsed = (datetime.now() - start_time).total_seconds()
        result = {
            'success': True,
            'municipio': municipio_codigo,
            'municipio_id': muni_id,
            'simulacion_id': simulacion_id,
            'nodos': len(wn.junction_name_list),
            'registros': total_registros,
            'alertas': alertas,
            'duracion': duration_hours,
            'ventana_inicio': base.isoformat(),
            'tiempo_segundos': round(elapsed, 2),
            'test_mode': test_mode,
        }
        logger.info(
            f"SIMULACION COMPLETADA: nodos={result['nodos']} "
            f"registros={result['registros']} alertas={alertas} t={elapsed:.2f}s"
        )
        return result

    except SimulationError:
        if conn:
            conn.rollback()
        raise
    except Exception as e:
        logger.error(f"Error en simulacion de {municipio_codigo}: {e}", exc_info=True)
        if conn:
            conn.rollback()
        raise SimulationError(f"Simulacion de {municipio_codigo} fallo: {e}") from e
    finally:
        if conn:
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


