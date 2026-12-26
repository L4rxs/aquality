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
    python3 simular.py cerete              # Una red especifico
    python3 simular.py todos              # Todos las redes
    python3 simular.py cerete --test      # Simulacion de prueba (sin guardar)
    python3 simular.py cerete --hours 24  # Simulacion de 24 horas

Acceso a datos (F10b): la sesión única de SQLAlchemy 2 + psycopg 3
(`api.core.database`); los resultados se escriben con COPY binario a una tabla
temporal y un upsert desde ella (`api.core.copia`).

Simulación incremental (F8): la ventana móvil de 24 h se simula entera, pero
solo se escriben las horas que aún no están guardadas para la red (en la
corrida horaria, la hora nueva: 24 veces menos filas). Si el modelo cambió
desde la última simulación (otra huella SHA-256 del ``.inp``, p. ej. tras
aprobar una calibración), se reescribe la ventana completa.
================================================================================
"""

import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

# Configuracion de logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger(__name__)


def get_default_inp_path(red_codigo: str) -> Path:
    """Ruta local del modelo activo de la red (F11: ``ModelStore``; adopta ``red_activa.inp`` si no tiene versión)."""
    from api.tasks.modelo_activo import ruta_activa

    return ruta_activa(red_codigo)


def get_all_active_municipalities(db: Session) -> list[dict[str, Any]]:
    """Redes activas (id, código y nombre), en orden de id."""
    filas = db.execute(
        text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE is_active = TRUE ORDER BY id")
    ).mappings()
    return [dict(f) for f in filas]


@contextmanager
def _sesion(db: Session | None) -> Iterator[Session]:
    """La sesión recibida (sin confirmar: decide quien llama) o una de tarea propia."""
    if db is not None:
        yield db
        return
    from api.core.database import sesion_de_tarea

    with sesion_de_tarea() as propia:
        yield propia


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


PASO_RESULTADOS_S = 3600


def ajustar_tiempos(wn: Any, duration_hours: int) -> dict[str, Any]:
    """
    Tiempos de la simulación sin forzar el paso hidráulico del modelo (F25).

    - La duración es la de la ventana (``duration_hours``).
    - El paso hidráulico, el de patrones, el de calidad, los controles y las
      reglas son los del modelo. Solo si el paso hidráulico pasa de 1 h se
      reduce a 1 h (EPANET haría lo mismo con un reporte horario).
    - El reporte es horario desde la hora 0: EPANET acorta los pasos para caer
      en cada hora de reporte, así que ``extract_results`` siempre encuentra
      ``t = h·3600`` y el guardado horario no cambia.

    Devuelve lo que se cambió, para dejarlo en el log.
    """
    t = wn.options.time
    antes = {"hydraulic_timestep": t.hydraulic_timestep, "report_timestep": t.report_timestep}
    t.duration = duration_hours * 3600
    if not t.hydraulic_timestep or t.hydraulic_timestep > PASO_RESULTADOS_S:
        t.hydraulic_timestep = PASO_RESULTADOS_S
    t.report_timestep = PASO_RESULTADOS_S
    t.report_start = 0
    return {"antes": antes, "paso_hidraulico_s": t.hydraulic_timestep}


VENTANA_MAXIMA_H = 48  # offset (hasta 23 h) + ventana de 24 h: lo más largo que simula la plataforma


def _motivo_epanet(rpt: Path) -> str | None:
    """Línea de EPANET que explica por qué se detuvo (``EXECUTION HALTED`` o ``Error``)."""
    if not rpt.exists():
        return None
    for linea in rpt.read_text(encoding="utf-8", errors="replace").splitlines():
        texto = linea.strip()
        if "HALTED" in texto.upper() or texto.lower().startswith("error"):
            return texto
    return None


def correr_epanet(wn: Any, carpeta: str) -> tuple[Any, list[str]]:
    """
    Corre EPANET (WNTR) en ``carpeta`` y devuelve los resultados y las horas sin convergencia.

    Si EPANET se detiene (p. ej. ``UNBALANCED STOP`` y el sistema queda
    desbalanceado), lanza `SimulationError` con la explicación en español en
    vez del error interno de WNTR al leer un archivo de resultados incompleto.
    """
    import warnings

    import wntr

    prefijo = os.path.join(carpeta, "sim")
    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        try:
            resultados = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=prefijo)
        except Exception as exc:
            motivo = _motivo_epanet(Path(prefijo + ".rpt"))
            if motivo and "HALTED" in motivo.upper():
                raise SimulationError(
                    f"EPANET detuvo la simulación: {motivo} El modelo tiene UNBALANCED STOP; corríjalo en EPANET "
                    "(o use UNBALANCED CONTINUE) y vuelva a subirlo."
                ) from exc
            raise SimulationError(f"EPANET no pudo simular el modelo: {motivo or exc}") from exc
    sin_convergencia = [
        str(a.message).removeprefix("Simulation did not converge at time ").rstrip(".")
        for a in avisos
        if "did not converge" in str(a.message)
    ]
    return resultados, sin_convergencia


def run_simulation(inp_path: str, duration_hours: int = 24) -> dict[str, Any]:
    """
    Corre una simulacion EPANET con WNTR (periodo extendido, resultados horarios).

    Los pasos de tiempo del modelo se respetan (ver `ajustar_tiempos`); antes
    de F25 se forzaba un paso hidráulico de 1 h.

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

    tiempos = ajustar_tiempos(wn, duration_hours)
    logger.info("Tiempos: %s", tiempos)

    logger.info(f"Duracion de simulacion: {duration_hours} horas")

    # Archivos temporales de EPANET aislados por ejecucion (por defecto WNTR
    # escribe temp.inp/.rpt/.bin en el CWD y dos workers se pisarian).
    with tempfile.TemporaryDirectory(prefix="aq_sim_") as tmpdir:
        results, sin_convergencia = correr_epanet(wn, tmpdir)
    if sin_convergencia:
        logger.warning("EPANET no convergió en: %s", ", ".join(sin_convergencia))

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
    # Calidad (F25): si el modelo pide AGE se guarda como edad del agua (h);
    # CHEMICAL o TRACE, como calidad (en las unidades del modelo). Sin
    # parámetro de calidad, NULL ("sin dato", nunca 0).
    opciones = getattr(wn, "options", None)
    parametro = str(opciones.quality.parameter).upper() if opciones is not None else "NONE"
    fila_q = None
    if parametro in ("AGE", "CHEMICAL", "TRACE") and "quality" in results.node:
        calidad = results.node["quality"]
        if t in calidad.index:
            fila_q = calidad.loc[t]

    registros = []
    for nodo_id in presiones.columns:
        q = float(fila_q[nodo_id]) if fila_q is not None else None
        registros.append(
            {
                "nodo_id": nodo_id,
                "presion": float(fila_p[nodo_id]),
                "demanda": float(fila_d[nodo_id]) * 1000,  # m3/s -> l/s
                "calidad": q if parametro in ("CHEMICAL", "TRACE") else None,
                "edad_agua": q / 3600 if (q is not None and parametro == "AGE") else None,  # s -> h
            }
        )
    return registros


# Columnas de la carga de resultados (tabla temporal; COPY binario exige el tipo).
_COLUMNAS_RESULTADOS = (
    ("nodo_id", "text"),
    ("timestamp", "timestamptz"),
    ("presion", "float8"),
    ("demanda", "float8"),
    ("calidad", "float8"),
    ("edad_agua", "float8"),
)


def save_results_to_db(
    db: Session, red_id: int, simulacion_id: int, timestamp: datetime, registros: list[dict[str, Any]]
) -> int:
    """
    Guarda (UPSERT) los resultados de una hora en simulation_results.

    Ver `guardar_resultados`, que escribe varias horas en una sola carga.
    """
    return guardar_resultados(db, red_id, simulacion_id, [(timestamp, registros)])


def guardar_resultados(
    db: Session,
    red_id: int,
    simulacion_id: int,
    horas: list[tuple[datetime, list[dict[str, Any]]]],
) -> int:
    """
    Guarda (UPSERT) los resultados de varias horas en simulation_results.

    COPY binario de todas las filas a una tabla temporal y un solo
    ``INSERT … SELECT … ON CONFLICT DO UPDATE`` desde ella: la simulación más
    reciente prevalece en todas las columnas que escribe, también ``calidad``
    y ``edad_agua`` (antes, DO NOTHING descartaba 23 de cada 24 horas y
    dejaba la serie aplanada, auditoría R1). Desde F8 la corrida horaria solo
    pasa aquí las horas nuevas; el conflicto se da al reescribir la ventana
    porque cambió el modelo, o si dos corridas coinciden. No confirma: la
    transacción es de quien llama, junto con el registro de la simulación.
    Los errores se propagan.
    """
    from api.core.copia import copiar_filas, crear_tabla_temporal

    filas = [
        (r["nodo_id"], ts, r["presion"], r["demanda"], r["calidad"], r["edad_agua"]) for ts, regs in horas for r in regs
    ]
    if not filas:
        return 0
    crear_tabla_temporal(db, "_carga_resultados", _COLUMNAS_RESULTADOS)
    copiar_filas(db, "_carga_resultados", _COLUMNAS_RESULTADOS, filas)
    db.execute(
        text("""
        INSERT INTO simulation_results
            (network_id, node_id, simulation_id, timestamp, pressure, demand, quality, water_age)
        SELECT :mun, nodo_id, :sim, timestamp, presion, demanda, calidad, edad_agua
          FROM _carga_resultados
        ON CONFLICT (network_id, node_id, timestamp) DO UPDATE SET
            simulation_id = EXCLUDED.simulation_id,
            pressure = EXCLUDED.pressure,
            demand = EXCLUDED.demand,
            quality = EXCLUDED.quality,
            water_age = EXCLUDED.water_age
    """),
        {"mun": red_id, "sim": simulacion_id},
    )
    return len(filas)


def horas_guardadas(db: Session, red_id: int, desde: datetime, hasta: datetime) -> set[datetime]:
    """Horas de ``[desde, hasta)`` que ya tienen resultados guardados para la red (lee solo esas particiones)."""
    filas = db.execute(
        text("""
        SELECT DISTINCT timestamp FROM simulation_results
         WHERE network_id = :mun AND timestamp >= :desde AND timestamp < :hasta
    """),
        {"mun": red_id, "desde": desde, "hasta": hasta},
    ).scalars()
    return set(filas)


def huella_ultima_simulacion(db: Session, red_id: int) -> str | None:
    """Huella SHA-256 del modelo con que se hizo la última simulación completada de la red (None si no consta)."""
    huella = db.execute(
        text("""
        SELECT parameters->>'modelo_sha256' FROM simulations
         WHERE network_id = :mun AND status = 'completada'
         ORDER BY id DESC LIMIT 1
    """),
        {"mun": red_id},
    ).scalar()
    return str(huella) if huella else None


def _sha256_archivo(ruta: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def horas_por_escribir(
    horas: list[tuple[datetime, list[dict[str, Any]]]],
    guardadas: set[datetime],
    huella_actual: str,
    huella_anterior: str | None,
    incremental: bool = True,
) -> tuple[list[tuple[datetime, list[dict[str, Any]]]], str]:
    """
    Horas de la ventana que hay que escribir y el modo (F8).

    - ``incremental`` y el mismo modelo que la última simulación: solo las
      horas que no están guardadas (la hora nueva y los huecos, si el beat
      se saltó alguna corrida).
    - Modelo distinto, sin huella anterior (simulaciones previas a F8) o
      ``incremental=False``: la ventana completa, que reemplaza lo guardado.
    """
    if incremental and huella_anterior is not None and huella_anterior == huella_actual:
        return [(ts, regs) for ts, regs in horas if ts not in guardadas], "incremental"
    return list(horas), "ventana_completa"


def create_simulation_record(
    db: Session,
    red_id: int,
    timestamp: datetime,
    duration_hours: int,
    inp_path: str,
    nodos_simulados: int,
    estado: str = "completada",
    error_mensaje: str | None = None,
    engine_version: str = "desconocida",
    parametros_extra: dict[str, Any] | None = None,
) -> int:
    """
    Crea el registro de la simulación y devuelve su id.

    ``parametros_extra`` se agrega a ``parametros`` (F8: huella del modelo y
    modo de escritura). Sin commit: el registro y sus resultados se confirman
    juntos (si falla la escritura no queda una simulación 'completada' sin
    datos).
    """
    simulacion_id = db.execute(
        text("""
        INSERT INTO simulations
            (network_id, timestamp, duration_hours, inp_file, simulated_nodes,
             status, error_message, parameters)
        VALUES (:mun, :ts, :dur, :inp, :nodos, :estado, :error, CAST(:parametros AS JSONB))
        RETURNING id
    """),
        {
            "mun": red_id,
            "ts": timestamp,
            "dur": duration_hours,
            "inp": inp_path,
            "nodos": nodos_simulados,
            "estado": estado,
            "error": error_mensaje,
            "parametros": json.dumps(
                {"engine": f"WNTR {engine_version}", "version": engine_version, **(parametros_extra or {})}
            ),
        },
    ).scalar_one()
    return int(simulacion_id)


# Alertas de presión de la simulación (F5) ----------------------------------
# Los umbrales salen de audit_rules por ServicioNormativo; aquí no hay ningún
# valor de presión fijo. Una alerta por red, tipo y periodo simulado (no una
# por nodo y hora): en v9, 1213 de 1592 nodos quedan bajo 15 mca en la
# simulación base, y una alerta por nodo inundaba la interfaz.
PEORES_NODOS = 5
# Fracción de nodos fuera de norma a partir de la cual el mensaje dice que la
# causa probable es el modelo o su calibración. No es un umbral de presión.
FRACCION_INDICIO_MODELO = 0.25


# F24c (D-M2-9): la misma severidad en /overview, la barra superior y el mapa.
SEVERIDAD_PRESION = {"presion_baja": "critical", "presion_alta": "warning"}


def _mca(v: float) -> str:
    return f"{v:.1f}".replace(".", ",") + " mca"


def _umbrales_red(db: Session, red_id: int) -> dict[str, dict[str, Any]]:
    from api.services.normativo import ServicioNormativo

    return ServicioNormativo(db).umbrales_presion_red(red_id)


def _alerta_agrupada(
    tipo: str, umbral: dict[str, Any], fuera: list[tuple[str, float]], evaluados: int, inicio: datetime, fin: datetime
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
        # F24c (D-M2-9): bajo la mínima del art. 61 es un incumplimiento (■ alarma), como en el
        # mapa y la barra superior; sobre la máxima, advertencia (▲).
        "severidad": SEVERIDAD_PRESION[tipo],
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
    db: Session, red_id: int, timestamp: datetime, umbrales: dict[str, dict[str, Any]] | None = None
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

    No confirma: la transacción es de quien llama (`simulate_red`).
    Devuelve el número de alertas creadas.
    """
    umbrales = umbrales or _umbrales_red(db, red_id)
    fin_dia = timestamp + timedelta(hours=24)

    db.execute(
        text("""
        UPDATE alerts SET is_active = FALSE
        WHERE network_id = :mun AND is_active = TRUE AND origin = 'simulacion'
          AND type IN ('presion_baja', 'presion_alta')
    """),
        {"mun": red_id},
    )

    # Solo uniones (nodos de consumo): en embalses y tanques la "presión" es
    # 0 o el nivel del agua, y la norma no aplica.
    consulta = db.execute(
        text("""
        SELECT r.node_id AS nodo_id, MIN(r.pressure), MAX(r.pressure)
          FROM simulation_results r
          JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
         WHERE r.network_id = :mun AND r.timestamp >= :ini AND r.timestamp < :fin
           AND r.pressure IS NOT NULL AND n.type = 'junction'
         GROUP BY r.node_id
    """),
        {"mun": red_id, "ini": timestamp, "fin": fin_dia},
    )
    filas = [(n, float(pmin), float(pmax)) for n, pmin, pmax in consulta.all()]
    evaluados = len(filas)

    lotes = []
    minima, maxima = umbrales["minima"], umbrales["maxima"]
    if minima["valor"] is not None:
        fuera = sorted(((n, pmin) for n, pmin, _ in filas if pmin < minima["valor"]), key=lambda x: x[1])
        if fuera:
            lotes.append(_alerta_agrupada("presion_baja", minima, fuera, evaluados, timestamp, fin_dia))
    else:
        logger.info("Red %s: presión mínima sin evaluar (%s)", red_id, minima["nota"])
    if maxima["valor"] is not None:
        fuera = sorted(((n, pmax) for n, _, pmax in filas if pmax > maxima["valor"]), key=lambda x: -x[1])
        if fuera:
            lotes.append(_alerta_agrupada("presion_alta", maxima, fuera, evaluados, timestamp, fin_dia))
    else:
        logger.info("Red %s: presión máxima sin evaluar (%s)", red_id, maxima["nota"])

    for a in lotes:
        db.execute(
            text("""
            INSERT INTO alerts
                (network_id, node_id, type, severity, threshold_used, current_value,
                 description, suggested_action, origin, detail)
            VALUES (:mun, NULL, :tipo, :sev, :umbral, :valor, :desc, :accion, 'simulacion', CAST(:detalle AS JSONB))
        """),
            {
                "mun": red_id,
                "tipo": a["tipo"],
                "sev": a["severidad"],
                "umbral": a["umbral"],
                "valor": a["valor"],
                "desc": a["descripcion"],
                "accion": a["accion"],
                "detalle": json.dumps(a["detalle"]),
            },
        )
        logger.warning("Alerta %s: %s", a["tipo"], a["descripcion"])

    return len(lotes)


def simulate_red(
    red_codigo: str,
    duration_hours: int = 24,
    test_mode: bool = False,
    now: datetime | None = None,
    db: Session | None = None,
    incremental: bool = True,
) -> dict[str, Any]:
    """
    Corre la simulacion de una red y persiste la ventana movil de 24 h.

    Con ``incremental`` (por defecto, F8) solo escribe las horas de la ventana
    que no estén guardadas, salvo que el modelo haya cambiado desde la última
    simulación (ver `horas_por_escribir`). Con ``db`` escribe en esa sesión y no confirma (la transacción es de quien
    llama); sin ella abre una sesión de tarea que confirma al terminar o
    revierte si algo falla. En ``test_mode`` no toca la base.

    Raises:
        SimulationError: si falta el .inp, la red o falla WNTR/BD.
            Ya no se devuelve {'success': False}: Celery debe ver el fallo
            para marcar FAILURE y reintentar (auditoria R5).
    """
    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"SIMULACION PARA: {red_codigo}")
    logger.info(f"Duracion: {duration_hours} horas | Modo test: {test_mode}")
    logger.info("=" * 60)

    inp_path = get_default_inp_path(red_codigo)
    if not inp_path.exists():
        raise SimulationError(f"Archivo .inp no encontrado: {inp_path}")

    ventana = calcular_ventana(now or datetime.now(COL_TZ), duration_hours)
    logger.info(
        f"Ventana: {ventana['base'].isoformat()} +{duration_hours}h "
        f"(simulacion desde 00:00, offset {ventana['offset_horas']}h)"
    )

    try:
        if test_mode:
            return _simular_y_guardar(None, red_codigo, inp_path, ventana, duration_hours, start_time)
        with _sesion(db) as sesion:
            return _simular_y_guardar(sesion, red_codigo, inp_path, ventana, duration_hours, start_time, incremental)
    except SimulationError:
        raise
    except Exception as e:
        logger.error(f"Error en simulacion de {red_codigo}: {e}", exc_info=True)
        raise SimulationError(f"Simulacion de {red_codigo} fallo: {e}") from e


def _simular_y_guardar(
    db: Session | None,
    red_codigo: str,
    inp_path: Path,
    ventana: dict[str, Any],
    duration_hours: int,
    start_time: datetime,
    incremental: bool = True,
) -> dict[str, Any]:
    """Simula con WNTR y, si hay sesión, guarda registro, resultados (las horas nuevas) y alertas."""
    import wntr

    from api.services.redes import id_por_codigo

    base = ventana["base"]
    offset = ventana["offset_horas"]
    muni_id = 1
    if db is not None:
        try:
            muni_id = id_por_codigo(db, red_codigo)
        except ValueError as e:
            raise SimulationError(str(e)) from e

    sim_result = run_simulation(str(inp_path), ventana["duracion_sim_horas"])
    wn = sim_result["wn"]
    results = sim_result["results"]

    horas = [(base + timedelta(hours=h), extract_results(results, wn, offset + h)) for h in range(duration_hours)]

    simulacion_id = 0
    total_registros = 0
    alertas = 0
    escritura = "sin_guardar"
    horas_escritas = 0
    if db is not None:
        huella = _sha256_archivo(inp_path)
        guardadas = horas_guardadas(db, muni_id, base, base + timedelta(hours=duration_hours))
        por_escribir, escritura = horas_por_escribir(
            horas, guardadas, huella, huella_ultima_simulacion(db, muni_id), incremental
        )
        horas_escritas = len(por_escribir)
        simulacion_id = create_simulation_record(
            db,
            muni_id,
            base,
            duration_hours,
            str(inp_path),
            len(wn.junction_name_list),
            engine_version=wntr.__version__,
            parametros_extra={"modelo_sha256": huella, "escritura": escritura, "horas_escritas": horas_escritas},
        )
        total_registros = guardar_resultados(db, muni_id, simulacion_id, por_escribir)
        alertas = check_alertas(db, muni_id, base)
        # F24a: caudal y sentido por enlace para el flujo animado del mapa
        from epanet.cartografia import actualizar_cartografia

        actualizar_cartografia(
            db,
            muni_id,
            simulacion_id,
            wn,
            results,
            offset * 3600,
            (offset + duration_hours) * 3600,
            escritura == "ventana_completa",
        )

    elapsed = (datetime.now() - start_time).total_seconds()
    result = {
        "success": True,
        "red": red_codigo,
        "red_id": muni_id,
        "simulacion_id": simulacion_id,
        "nodos": len(wn.junction_name_list),
        "registros": total_registros,
        "escritura": escritura,
        "horas_escritas": horas_escritas,
        "alertas": alertas,
        "duracion": duration_hours,
        "ventana_inicio": base.isoformat(),
        "tiempo_segundos": round(elapsed, 2),
        "test_mode": db is None,
    }
    logger.info(
        f"SIMULACION COMPLETADA: nodos={result['nodos']} "
        f"registros={result['registros']} ({escritura}, {horas_escritas} h) alertas={alertas} t={elapsed:.2f}s"
    )
    return result


def simulate_all(duration_hours: int = 24, test_mode: bool = False) -> list[dict[str, Any]]:
    """Corre la simulación de todas las redes activas, cada una en su propia transacción."""
    from api.core.database import sesion_de_tarea

    with sesion_de_tarea() as db:
        redes = get_all_active_municipalities(db)

    logger.info(f"Redes a simular: {len(redes)}")

    results = []
    for muni in redes:
        try:
            result = simulate_red(muni["codigo"], duration_hours=duration_hours, test_mode=test_mode)
            results.append(result)
        except Exception as e:
            logger.error(f"Error simulando {muni['codigo']}: {e}", exc_info=True)
            results.append({"success": False, "red": muni["codigo"], "error": str(e)})

    return results
