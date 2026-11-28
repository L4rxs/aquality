#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
================================================================================
Aquality - Script de Simulacion Hidraulica con WNTR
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

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from core.config import ROOT_DIR, get_database_url
from db.database import get_municipio_id

# Configuracion de logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger(__name__)


def get_default_inp_path(municipio_codigo: str) -> Path:
    """Obtiene la ruta por defecto del archivo .inp"""
    inp_path = ROOT_DIR / "epanet" / "modelos" / municipio_codigo / "red_activa.inp"
    return inp_path


def get_all_active_municipalities(conn) -> list[dict[str, Any]]:
    """Obtiene lista de municipios activos"""
    cur = conn.cursor()
    cur.execute("""
        SELECT id, codigo, nombre
        FROM municipios
        WHERE activo = TRUE
        ORDER BY id
    """)
    results = [{"id": row[0], "codigo": row[1], "nombre": row[2]} for row in cur.fetchall()]
    cur.close()
    return results


# Zona horaria operativa: los patrones de demanda EPANET (hora 0 = 00:00)
# se interpretan en hora local de Colombia.
COL_TZ = timezone(timedelta(hours=-5))


class SimulationError(RuntimeError):
    """Fallo real de simulacion. Se propaga para que Celery lo registre y reintente."""


def calcular_ventana(now: datetime, duration_hours: int = 24) -> dict[str, Any]:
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


def run_simulation(inp_path: str, duration_hours: int = 24) -> dict[str, Any]:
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

    return {"success": True, "wn": wn, "results": results, "duration_hours": duration_hours}


def extract_results(results: Any, wn: Any, hour: int) -> list[dict[str, Any]]:
    """
    Extrae los resultados de la hora `hour` (desde t=0) de la simulacion.

    Lanza SimulationError si la hora no existe en los resultados: preferimos
    un fallo visible a guardar ceros silenciosos.
    """
    presiones = results.node["pressure"]
    demandas = results.node["demand"]
    t = hour * 3600

    if t not in presiones.index:
        raise SimulationError(f"La hora {hour} (t={t}s) no existe en los resultados de la simulacion")

    fila_p = presiones.loc[t]
    fila_d = demandas.loc[t]

    registros = []
    for nodo_id in presiones.columns:
        registros.append(
            {
                "nodo_id": nodo_id,
                "presion": float(fila_p[nodo_id]),
                "demanda": float(fila_d[nodo_id]) * 1000,  # m3/s -> l/s
                "calidad": None,
                "edad_agua": None,
            }
        )
    return registros


def save_results_to_db(
    conn, municipio_id: int, simulacion_id: int, timestamp: datetime, registros: list[dict[str, Any]]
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
        (municipio_id, r["nodo_id"], simulacion_id, timestamp, r["presion"], r["demanda"], r["calidad"], r["edad_agua"])
        for r in registros
    ]
    cur = conn.cursor()
    try:
        execute_values(
            cur,
            """
            INSERT INTO resultados_simulacion
            (municipio_id, nodo_id, simulacion_id, timestamp,
             presion, demanda, calidad, edad_agua)
            VALUES %s
            ON CONFLICT (municipio_id, nodo_id, timestamp) DO UPDATE SET
                simulacion_id = EXCLUDED.simulacion_id,
                presion = EXCLUDED.presion,
                demanda = EXCLUDED.demanda
        """,
            filas,
            page_size=1000,
        )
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
    estado: str = "completada",
    error_mensaje: str | None = None,
    engine_version: str = "desconocida",
) -> int:
    """Crea un registro de simulacion en la base de datos"""
    cur = conn.cursor()

    cur.execute(
        """
        INSERT INTO simulaciones
        (municipio_id, timestamp, duracion_horas, archivo_inp, nodos_simulados,
         estado, error_mensaje, parametros)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
    """,
        (
            municipio_id,
            timestamp,
            duration_hours,
            inp_path,
            nodos_simulados,
            estado,
            error_mensaje,
            json.dumps({"engine": f"WNTR {engine_version}", "version": engine_version}),
        ),
    )

    simulacion_id = cur.fetchone()[0]
    # Sin commit aqui: el registro y sus resultados se confirman juntos en
    # simulate_municipio (si falla la escritura no queda una simulacion
    # 'completada' sin datos).
    cur.close()

    return simulacion_id


# Alertas de presión de la simulación (F5) ----------------------------------
# Los umbrales salen de audit_rules por ServicioNormativo; aquí no hay ningún
# valor de presión fijo. Una alerta por red, tipo y periodo simulado (no una
# por nodo y hora): en v9, 1213 de 1592 nodos quedan bajo 15 mca en la
# simulación base, y una alerta por nodo inundaba la interfaz.
PEORES_NODOS = 5
# Fracción de nodos fuera de norma a partir de la cual el mensaje dice que la
# causa probable es el modelo o su calibración. No es un umbral de presión.
FRACCION_INDICIO_MODELO = 0.25


def _mca(v: float) -> str:
    return f"{v:.1f}".replace(".", ",") + " mca"


def _umbrales_red(municipio_id: int) -> dict[str, dict[str, Any]]:
    from api.core.database import SessionLocal
    from api.services.normativo import ServicioNormativo

    with SessionLocal() as db:
        return ServicioNormativo(db).umbrales_presion_red(municipio_id)


def _alerta_agrupada(
    tipo: str, umbral: dict[str, Any], fuera: list[tuple], evaluados: int, inicio: datetime, fin: datetime
) -> dict[str, Any]:
    """Texto, severidad y evidencia de la alerta agrupada de un tipo."""
    baja = tipo == "presion_baja"
    peores = fuera[:PEORES_NODOS]
    fraccion = len(fuera) / evaluados if evaluados else 0.0
    indicio_modelo = fraccion >= FRACCION_INDICIO_MODELO
    regla = f"{umbral['regla']}, {umbral['nota']}" if umbral.get("nota") else umbral["regla"]
    if umbral.get("estado") == "pendiente_revision_ingeniero":
        regla += ", regla pendiente de revisión"
    periodo = f"{inicio:%d-%m-%Y %H:%M} a {fin:%d-%m-%Y %H:%M}"
    if baja:
        texto = (
            f"Simulación {periodo}: {len(fuera)} de {evaluados} nodos quedan por debajo de "
            f"{_mca(umbral['valor'])} ({regla}) en alguna hora."
        )
    else:
        texto = (
            f"Simulación {periodo}: {len(fuera)} de {evaluados} nodos superan "
            f"{_mca(umbral['valor'])} ({regla}) en alguna hora; la presión estática es aún mayor."
        )
    texto += " Peores: " + ", ".join(f"{n} ({_mca(p)})" for n, p in peores) + "."
    if indicio_modelo:
        texto += (
            f" Con el {round(fraccion * 100)} % de los nodos fuera de norma, la causa probable es el "
            "modelo o su calibración (demandas, cotas, rugosidades), no la norma."
        )
        accion = "Revisar la calibración del modelo antes de actuar en campo y medir con manómetro en los peores nodos."
    else:
        accion = "Resultado del modelo, no de una medición: confirmar con manómetro en los nodos señalados."
    return {
        "tipo": tipo,
        "severidad": "warning",
        "umbral": umbral["valor"],
        "valor": peores[0][1],
        "descripcion": texto,
        "accion": accion,
        "detalle": {
            "evidencia": "simulacion",
            "regla": umbral["regla"],
            "estado_regla": umbral.get("estado"),
            "umbral_mca": umbral["valor"],
            "periodo": {"inicio": inicio.isoformat(), "fin": fin.isoformat()},
            "nodos_afectados": len(fuera),
            "nodos_evaluados": evaluados,
            "fraccion": round(fraccion, 4),
            "indicio_modelo": indicio_modelo,
            "peores": [{"nodo_id": n, "presion_mca": round(p, 3)} for n, p in peores],
        },
    }


def check_alertas(
    conn, municipio_id: int, timestamp: datetime, umbrales: dict[str, dict[str, Any]] | None = None
) -> int:
    """
    Alertas de presión de la ventana simulada (24 h desde ``timestamp``).

    - Umbrales: presión mínima del Art. 61 según la población de la red y
      máxima estática del Art. 62, de `audit_rules` (ServicioNormativo). Sin
      regla aplicable (p. ej. red sin población) ese tipo no se evalúa.
    - Solo uniones: embalses y tanques no tienen presión de servicio.
    - Una alerta por red, tipo y periodo, con el conteo de nodos, los peores
      nodos y la regla usada; ``nodo_id`` queda NULL. Origen ``simulacion``:
      es un resultado del modelo, no una medición.
    - Antes de crear el lote se desactivan las alertas de simulación vigentes
      de la red (el histórico se conserva).

    Devuelve el número de alertas creadas.
    """
    umbrales = umbrales or _umbrales_red(municipio_id)
    fin_dia = timestamp + timedelta(hours=24)
    cur = conn.cursor()

    cur.execute(
        """
        UPDATE alertas SET activa = FALSE
        WHERE municipio_id = %s AND activa = TRUE AND origen = 'simulacion'
          AND tipo IN ('presion_baja', 'presion_alta')
    """,
        (municipio_id,),
    )

    # Solo uniones (nodos de consumo): en embalses y tanques la "presión" es
    # 0 o el nivel del agua, y la norma no aplica.
    cur.execute(
        """
        SELECT r.nodo_id, MIN(r.presion), MAX(r.presion)
          FROM resultados_simulacion r
          JOIN nodos n ON n.municipio_id = r.municipio_id AND n.id = r.nodo_id
         WHERE r.municipio_id = %s AND r.timestamp >= %s AND r.timestamp < %s
           AND r.presion IS NOT NULL AND n.tipo = 'junction'
         GROUP BY r.nodo_id
    """,
        (municipio_id, timestamp, fin_dia),
    )
    filas = [(n, float(pmin), float(pmax)) for n, pmin, pmax in cur.fetchall()]
    evaluados = len(filas)

    lotes = []
    minima, maxima = umbrales["minima"], umbrales["maxima"]
    if minima["valor"] is not None:
        fuera = sorted(((n, pmin) for n, pmin, _ in filas if pmin < minima["valor"]), key=lambda x: x[1])
        if fuera:
            lotes.append(_alerta_agrupada("presion_baja", minima, fuera, evaluados, timestamp, fin_dia))
    else:
        logger.info("Red %s: presión mínima sin evaluar (%s)", municipio_id, minima["nota"])
    if maxima["valor"] is not None:
        fuera = sorted(((n, pmax) for n, _, pmax in filas if pmax > maxima["valor"]), key=lambda x: -x[1])
        if fuera:
            lotes.append(_alerta_agrupada("presion_alta", maxima, fuera, evaluados, timestamp, fin_dia))
    else:
        logger.info("Red %s: presión máxima sin evaluar (%s)", municipio_id, maxima["nota"])

    for a in lotes:
        cur.execute(
            """
            INSERT INTO alertas
                (municipio_id, nodo_id, tipo, severidad, umbral_utilizado, valor_actual,
                 descripcion, accion_sugerida, origen, detalle)
            VALUES (%s, NULL, %s, %s, %s, %s, %s, %s, 'simulacion', %s::jsonb)
        """,
            (
                municipio_id,
                a["tipo"],
                a["severidad"],
                a["umbral"],
                a["valor"],
                a["descripcion"],
                a["accion"],
                json.dumps(a["detalle"]),
            ),
        )
        logger.warning("Alerta %s: %s", a["tipo"], a["descripcion"])

    conn.commit()
    cur.close()
    return len(lotes)


def simulate_municipio(
    municipio_codigo: str,
    duration_hours: int = 24,
    test_mode: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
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
    logger.info(f"Ventana: {base.isoformat()} +{duration_hours}h (simulacion desde 00:00, offset {offset}h)")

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
        wn = sim_result["wn"]
        results = sim_result["results"]

        simulacion_id = 0
        if not test_mode:
            simulacion_id = create_simulation_record(
                conn,
                muni_id,
                base,
                duration_hours,
                str(inp_path),
                len(wn.junction_name_list),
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
            assert conn is not None
            alertas = check_alertas(conn, muni_id, base)
            conn.commit()

        elapsed = (datetime.now() - start_time).total_seconds()
        result = {
            "success": True,
            "municipio": municipio_codigo,
            "municipio_id": muni_id,
            "simulacion_id": simulacion_id,
            "nodos": len(wn.junction_name_list),
            "registros": total_registros,
            "alertas": alertas,
            "duracion": duration_hours,
            "ventana_inicio": base.isoformat(),
            "tiempo_segundos": round(elapsed, 2),
            "test_mode": test_mode,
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


def simulate_all(duration_hours: int = 24, test_mode: bool = False) -> list[dict[str, Any]]:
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
            result = simulate_municipio(muni["codigo"], duration_hours=duration_hours, test_mode=test_mode)
            results.append(result)
        except Exception as e:
            logger.error(f"Error simulando {muni['codigo']}: {e}", exc_info=True)
            results.append({"success": False, "municipio": muni["codigo"], "error": str(e)})

    return results
