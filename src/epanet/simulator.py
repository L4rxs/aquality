#!/usr/bin/env python3
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality - hydraulic simulation with WNTR.

Runs EPANET simulations with WNTR and stores the results in PostgreSQL.

Use:
    python -m epanet.simulator cerete              # one network
    python -m epanet.simulator todos               # every network
    python -m epanet.simulator cerete --test       # trial simulation (nothing is stored)
    python -m epanet.simulator cerete --hours 24   # 24-hour simulation

Data access (F10b): the single SQLAlchemy 2 + psycopg 3 session (`api.core.database`); the
results are written with binary COPY to a temporary table and an upsert from it
(`api.core.bulk_copy`).

Incremental simulation (F8): the 24 h moving window is simulated whole, but only the hours not
yet stored for the network are written (in the hourly run, the new hour: 24 times fewer rows).
If the model changed since the latest simulation (another SHA-256 fingerprint of the ``.inp``,
e.g. after approving a calibration), the full window is rewritten.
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

# Logging configuration
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger(__name__)


def get_default_inp_path(network_code: str) -> Path:
    """Local path of the network's active model (F11: ``ModelStore``; adopts ``red_activa.inp`` if it has no version)."""
    from api.tasks.modelo_activo import ruta_activa

    return ruta_activa(network_code)


def get_all_active_municipalities(db: Session) -> list[dict[str, Any]]:
    """Active networks (id, code and name), ordered by id."""
    rows = db.execute(
        text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE is_active = TRUE ORDER BY id")
    ).mappings()
    return [dict(f) for f in rows]


@contextmanager
def _session(db: Session | None) -> Iterator[Session]:
    """The given session (not committed: the caller decides) or one of its own task."""
    if db is not None:
        yield db
        return
    from api.core.database import task_session

    with task_session() as own:
        yield own


# Operating time zone: EPANET's demand patterns (hour 0 = 00:00) are read in Colombian local time.
COL_TZ = timezone(timedelta(hours=-5))


class SimulationError(RuntimeError):
    """Real simulation failure. It is propagated so Celery records it and retries."""


def compute_window(now: datetime, duration_hours: int = 24) -> dict[str, Any]:
    """
    Computes the moving window of results aligned with the pattern's clock.

    The window ends at the last full hour (never in the future) and covers `duration_hours` hours:
    [base, base + duration_hours).

    So that hour h of the EPANET pattern is hour h of the clock, the simulation starts at 00:00 of
    the day of `base` and lasts `offset_hours + duration_hours` hours. That way the value stored
    for 07:00 is that of the pattern's 07:00 peak hour, not of an arbitrary hour.

    Returns:
        dict with: base (aware datetime), epoch (00:00 of the day of base), offset_hours (hours
        between epoch and base) and the total hours of the simulation.
    """
    if now.tzinfo is None:
        raise ValueError("now debe tener zona horaria")
    now_local = now.astimezone(COL_TZ)
    end = now_local.replace(minute=0, second=0, microsecond=0)
    base = end - timedelta(hours=duration_hours)
    epoch = base.replace(hour=0)
    offset_hours = int((base - epoch).total_seconds() // 3600)
    return {
        "base": base,
        "epoch": epoch,
        "offset_horas": offset_hours,
        "duracion_sim_horas": offset_hours + duration_hours,
    }


RESULT_STEP_S = 3600


def adjust_times(wn: Any, duration_hours: int) -> dict[str, Any]:
    """
    Times of the simulation without forcing the model's hydraulic step (F25).

    - The duration is the window's (``duration_hours``).
    - The hydraulic, pattern and quality steps, the controls and the rules are the model's. Only
      if the hydraulic step exceeds 1 h is it reduced to 1 h (EPANET would do the same with an
      hourly report).
    - The report is hourly from hour 0: EPANET shortens the steps to land on each report hour, so
      ``extract_results`` always finds ``t = h·3600`` and the hourly storage does not change.

    Returns what changed, to leave it in the log.
    """
    t = wn.options.time
    before = {"hydraulic_timestep": t.hydraulic_timestep, "report_timestep": t.report_timestep}
    t.duration = duration_hours * 3600
    if not t.hydraulic_timestep or t.hydraulic_timestep > RESULT_STEP_S:
        t.hydraulic_timestep = RESULT_STEP_S
    t.report_timestep = RESULT_STEP_S
    t.report_start = 0
    return {"antes": before, "paso_hidraulico_s": t.hydraulic_timestep}


MAX_WINDOW_H = 48  # offset (up to 23 h) + 24 h window: the longest the platform simulates


def _epanet_reason(rpt: Path) -> str | None:
    """EPANET line that explains why it stopped (``EXECUTION HALTED`` or ``Error``)."""
    if not rpt.exists():
        return None
    for line in rpt.read_text(encoding="utf-8", errors="replace").splitlines():
        text_value = line.strip()
        if "HALTED" in text_value.upper() or text_value.lower().startswith("error"):
            return text_value
    return None


def run_epanet(wn: Any, folder: str) -> tuple[Any, list[str]]:
    """
    Runs EPANET (WNTR) in ``folder`` and returns the results and the hours without convergence.

    If EPANET stops (e.g. ``UNBALANCED STOP`` and the system stays unbalanced), it raises
    `SimulationError` with the explanation in Spanish instead of WNTR's internal error when reading
    an incomplete results file.
    """
    import warnings

    import wntr

    prefix = os.path.join(folder, "sim")
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        try:
            results = wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=prefix)
        except Exception as exc:
            reason = _epanet_reason(Path(prefix + ".rpt"))
            if reason and "HALTED" in reason.upper():
                raise SimulationError(
                    f"EPANET detuvo la simulación: {reason} El modelo tiene UNBALANCED STOP; corríjalo en EPANET "
                    "(o use UNBALANCED CONTINUE) y vuelva a subirlo."
                ) from exc
            raise SimulationError(f"EPANET no pudo simular el modelo: {reason or exc}") from exc
    not_converged = [
        str(a.message).removeprefix("Simulation did not converge at time ").rstrip(".")
        for a in notices
        if "did not converge" in str(a.message)
    ]
    return results, not_converged


def run_simulation(inp_path: str, duration_hours: int = 24) -> dict[str, Any]:
    """
    Runs an EPANET simulation with WNTR (extended period, hourly results).

    The model's time steps are respected (see `adjust_times`); before F25 a 1 h hydraulic step was
    forced.

    Args:
        inp_path: Path of the .inp file
        duration_hours: Total duration to simulate from t=0 (00:00 of the pattern)

    Returns:
        Dictionary with the model and WNTR's results.
    """
    import tempfile

    import wntr

    logger.info(f"Cargando modelo desde: {inp_path}")
    wn = wntr.network.WaterNetworkModel(inp_path)

    timings = adjust_times(wn, duration_hours)
    logger.info("Tiempos: %s", timings)

    logger.info(f"Duracion de simulacion: {duration_hours} horas")

    # EPANET's temporary files isolated per run (by default WNTR writes temp.inp/.rpt/.bin in the CWD and two workers
    # would overwrite each other).
    with tempfile.TemporaryDirectory(prefix="aq_sim_") as tmpdir:
        results, not_converged = run_epanet(wn, tmpdir)
    if not_converged:
        logger.warning("EPANET no convergió en: %s", ", ".join(not_converged))

    logger.info("Simulacion completada exitosamente")

    return {"success": True, "wn": wn, "results": results, "duration_hours": duration_hours}


def extract_results(results: Any, wn: Any, hour: int) -> list[dict[str, Any]]:
    """
    Extracts the results of hour `hour` (from t=0) of the simulation.

    Raises SimulationError if the hour is not in the results: a visible failure is better than
    silently storing zeros.
    """
    pressures = results.node["pressure"]
    demands = results.node["demand"]
    t = hour * 3600

    if t not in pressures.index:
        raise SimulationError(f"La hora {hour} (t={t}s) no existe en los resultados de la simulacion")

    pressure_row = pressures.loc[t]
    demand_row = demands.loc[t]
    # Quality (F25): if the model asks for AGE it is stored as water age (h); CHEMICAL or TRACE, as quality (in the
    # model's units). Without a quality parameter, NULL ("no data", never 0).
    options = getattr(wn, "options", None)
    parameter = str(options.quality.parameter).upper() if options is not None else "NONE"
    flow_row = None
    if parameter in ("AGE", "CHEMICAL", "TRACE") and "quality" in results.node:
        quality = results.node["quality"]
        if t in quality.index:
            flow_row = quality.loc[t]

    records = []
    for node_id in pressures.columns:
        q = float(flow_row[node_id]) if flow_row is not None else None
        records.append(
            {
                "nodo_id": node_id,
                "presion": float(pressure_row[node_id]),
                "demanda": float(demand_row[node_id]) * 1000,  # m3/s -> l/s
                "calidad": q if parameter in ("CHEMICAL", "TRACE") else None,
                "edad_agua": q / 3600 if (q is not None and parameter == "AGE") else None,  # s -> h
            }
        )
    return records


# Columns of the results load (temporary table; binary COPY requires the type).
_RESULT_COLUMNS = (
    ("nodo_id", "text"),
    ("timestamp", "timestamptz"),
    ("presion", "float8"),
    ("demanda", "float8"),
    ("calidad", "float8"),
    ("edad_agua", "float8"),
)


def save_results_to_db(
    db: Session, network_id: int, simulation_id: int, timestamp: datetime, records: list[dict[str, Any]]
) -> int:
    """
    Stores (UPSERT) the results of one hour in simulation_results.

    See `save_results`, which writes several hours in a single load.
    """
    return save_results(db, network_id, simulation_id, [(timestamp, records)])


def save_results(
    db: Session,
    network_id: int,
    simulation_id: int,
    hours: list[tuple[datetime, list[dict[str, Any]]]],
) -> int:
    """
    Stores (UPSERT) the results of several hours in simulation_results.

    Binary COPY of all the rows to a temporary table and a single
    ``INSERT … SELECT … ON CONFLICT DO UPDATE`` from it: the most recent simulation prevails in
    every column it writes, also the quality and the water age (DO NOTHING used to discard 23 of
    every 24 hours and left the series flat, audit R1). Since F8 the hourly run only passes the new
    hours here; the conflict happens when the window is rewritten because the model changed, or if
    two runs coincide. It does not commit: the transaction belongs to the caller, together with the
    record of the simulation. Errors are propagated.
    """
    from api.core.bulk_copy import copy_rows, create_temp_table

    rows = [
        (r["nodo_id"], ts, r["presion"], r["demanda"], r["calidad"], r["edad_agua"]) for ts, regs in hours for r in regs
    ]
    if not rows:
        return 0
    create_temp_table(db, "_carga_resultados", _RESULT_COLUMNS)
    copy_rows(db, "_carga_resultados", _RESULT_COLUMNS, rows)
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
        {"mun": network_id, "sim": simulation_id},
    )
    return len(rows)


def saved_hours(db: Session, network_id: int, since: datetime, until: datetime) -> set[datetime]:
    """Hours of ``[since, until)`` that already have stored results for the network (reads only those partitions)."""
    rows = db.execute(
        text("""
        SELECT DISTINCT timestamp FROM simulation_results
         WHERE network_id = :mun AND timestamp >= :desde AND timestamp < :hasta
    """),
        {"mun": network_id, "desde": since, "hasta": until},
    ).scalars()
    return set(rows)


def last_simulation_fingerprint(db: Session, network_id: int) -> str | None:
    """SHA-256 fingerprint of the model used in the network's latest completed simulation (None if unknown)."""
    fingerprint = db.execute(
        text("""
        SELECT parameters->>'modelo_sha256' FROM simulations
         WHERE network_id = :mun AND status = 'completada'
         ORDER BY id DESC LIMIT 1
    """),
        {"mun": network_id},
    ).scalar()
    return str(fingerprint) if fingerprint else None


def _file_sha256(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def hours_to_write(
    hours: list[tuple[datetime, list[dict[str, Any]]]],
    saved_items: set[datetime],
    current_fingerprint: str,
    previous_fingerprint: str | None,
    incremental: bool = True,
) -> tuple[list[tuple[datetime, list[dict[str, Any]]]], str]:
    """
    Hours of the window that must be written and the mode (F8).

    - ``incremental`` and the same model as the latest simulation: only the hours not stored (the
      new hour and the gaps, if the beat skipped a run).
    - Different model, no previous fingerprint (simulations from before F8) or
      ``incremental=False``: the full window, which replaces what was stored.
    """
    if incremental and previous_fingerprint is not None and previous_fingerprint == current_fingerprint:
        return [(ts, regs) for ts, regs in hours if ts not in saved_items], "incremental"
    return list(hours), "ventana_completa"


def create_simulation_record(
    db: Session,
    network_id: int,
    timestamp: datetime,
    duration_hours: int,
    inp_path: str,
    simulated_nodes: int,
    status: str = "completada",
    error_message: str | None = None,
    engine_version: str = "desconocida",
    extra_parameters: dict[str, Any] | None = None,
) -> int:
    """
    Creates the record of the simulation and returns its id.

    ``extra_parameters`` is added to the parameters (F8: fingerprint of the model and write mode).
    No commit: the record and its results are committed together (if writing fails there is no
    'completada' simulation without data).
    """
    simulation_id = db.execute(
        text("""
        INSERT INTO simulations
            (network_id, timestamp, duration_hours, inp_file, simulated_nodes,
             status, error_message, parameters)
        VALUES (:mun, :ts, :dur, :inp, :nodos, :estado, :error, CAST(:parametros AS JSONB))
        RETURNING id
    """),
        {
            "mun": network_id,
            "ts": timestamp,
            "dur": duration_hours,
            "inp": inp_path,
            "nodos": simulated_nodes,
            "estado": status,
            "error": error_message,
            "parametros": json.dumps(
                {"engine": f"WNTR {engine_version}", "version": engine_version, **(extra_parameters or {})}
            ),
        },
    ).scalar_one()
    return int(simulation_id)


# Pressure alerts of the simulation (F5). The thresholds come from audit_rules through RegulatoryService; there is no
# fixed pressure value here. One alert per network, type and simulated period (not one per node and hour): on v9, 1213
# of 1592 nodes are below 15 mwc in the base simulation, and one alert per node flooded the interface.
WORST_NODES = 5
# Fraction of nodes out of standard from which the message says the likely cause is the model or its calibration. It is
# not a pressure threshold.
MODEL_HINT_FRACTION = 0.25


# F24c (D-M2-9): the same severity in /overview, the top bar and the map.
PRESSURE_SEVERITY = {"presion_baja": "critical", "presion_alta": "warning"}


def _mwc(v: float) -> str:
    return f"{v:.1f}".replace(".", ",") + " mca"


def _network_thresholds(db: Session, network_id: int) -> dict[str, dict[str, Any]]:
    from api.services.regulatory import RegulatoryService

    return RegulatoryService(db).network_pressure_thresholds(network_id)


def _grouped_alert(
    kind: str,
    threshold: dict[str, Any],
    outside: list[tuple[str, float]],
    evaluated: int,
    start: datetime,
    end: datetime,
) -> dict[str, Any]:
    """Text, severity and evidence of the grouped alert of a type."""
    low = kind == "presion_baja"
    worst_items = outside[:WORST_NODES]
    fraction = len(outside) / evaluated if evaluated else 0.0
    model_hint = fraction >= MODEL_HINT_FRACTION
    rule = f"{threshold['regla']}, {threshold['nota']}" if threshold.get("nota") else threshold["regla"]
    if threshold.get("estado") == "pendiente_revision_ingeniero":
        rule += ", regla pendiente de revisión"
    period = f"{start:%d-%m-%Y %H:%M} a {end:%d-%m-%Y %H:%M}"
    if low:
        text_value = (
            f"Simulación {period}: {len(outside)} de {evaluated} nodos quedan por debajo de "
            f"{_mwc(threshold['valor'])} ({rule}) en alguna hora."
        )
    else:
        text_value = (
            f"Simulación {period}: {len(outside)} de {evaluated} nodos superan "
            f"{_mwc(threshold['valor'])} ({rule}) en alguna hora; la presión estática es aún mayor."
        )
    text_value += " Peores: " + ", ".join(f"{n} ({_mwc(p)})" for n, p in worst_items) + "."
    if model_hint:
        text_value += (
            f" Con el {round(fraction * 100)} % de los nodos fuera de norma, la causa probable es el "
            "modelo o su calibración (demandas, cotas, rugosidades), no la norma."
        )
        action = "Revisar la calibración del modelo antes de actuar en campo y medir con manómetro en los peores nodos."
    else:
        action = "Resultado del modelo, no de una medición: confirmar con manómetro en los nodos señalados."
    return {
        "tipo": kind,
        # F24c (D-M2-9): below the art. 61 minimum is a breach (■ alarm), as on the map and the top bar; above the
        # maximum, a warning (▲).
        "severidad": PRESSURE_SEVERITY[kind],
        "umbral": threshold["valor"],
        "valor": worst_items[0][1],
        "descripcion": text_value,
        "accion": action,
        "detalle": {
            "evidencia": "simulacion",
            "regla": threshold["regla"],
            "estado_regla": threshold.get("estado"),
            "umbral_mca": threshold["valor"],
            "periodo": {"inicio": start.isoformat(), "fin": end.isoformat()},
            "nodos_afectados": len(outside),
            "nodos_evaluados": evaluated,
            "fraccion": round(fraction, 4),
            "indicio_modelo": model_hint,
            "peores": [{"nodo_id": n, "presion_mca": round(p, 3)} for n, p in worst_items],
        },
    }


def check_alerts(
    db: Session, network_id: int, timestamp: datetime, thresholds: dict[str, dict[str, Any]] | None = None
) -> int:
    """
    Pressure alerts of the simulated window (24 h from ``timestamp``).

    - Thresholds: art. 61 minimum pressure for the network's population and art. 62 maximum static
      pressure, from `audit_rules` (RegulatoryService). Without an applicable rule (e.g. a network
      without population) that type is not evaluated.
    - Junctions only: reservoirs and tanks have no service pressure.
    - One alert per network, type and period, with the node count, the worst nodes and the rule
      used; ``node_id`` stays NULL. Source ``simulacion``: it is a result of the model, not a
      measurement.
    - Before creating the batch, the network's current simulation alerts are deactivated (the
      history is kept).

    It does not commit: the transaction belongs to the caller (`simulate_network`). Returns the
    number of alerts created.
    """
    thresholds = thresholds or _network_thresholds(db, network_id)
    day_end = timestamp + timedelta(hours=24)

    db.execute(
        text("""
        UPDATE alerts SET is_active = FALSE
        WHERE network_id = :mun AND is_active = TRUE AND origin = 'simulacion'
          AND type IN ('presion_baja', 'presion_alta')
    """),
        {"mun": network_id},
    )

    # Junctions only (consumption nodes): in reservoirs and tanks the "pressure" is
    # 0 or the water level, and the standard does not apply.
    query = db.execute(
        text("""
        SELECT r.node_id AS nodo_id, MIN(r.pressure), MAX(r.pressure)
          FROM simulation_results r
          JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
         WHERE r.network_id = :mun AND r.timestamp >= :ini AND r.timestamp < :fin
           AND r.pressure IS NOT NULL AND n.type = 'junction'
         GROUP BY r.node_id
    """),
        {"mun": network_id, "ini": timestamp, "fin": day_end},
    )
    rows = [(n, float(pmin), float(pmax)) for n, pmin, pmax in query.all()]
    evaluated = len(rows)

    batches = []
    minimum, maximum = thresholds["minima"], thresholds["maxima"]
    if minimum["valor"] is not None:
        outside = sorted(((n, pmin) for n, pmin, _ in rows if pmin < minimum["valor"]), key=lambda x: x[1])
        if outside:
            batches.append(_grouped_alert("presion_baja", minimum, outside, evaluated, timestamp, day_end))
    else:
        logger.info("Red %s: presión mínima sin evaluar (%s)", network_id, minimum["nota"])
    if maximum["valor"] is not None:
        outside = sorted(((n, pmax) for n, _, pmax in rows if pmax > maximum["valor"]), key=lambda x: -x[1])
        if outside:
            batches.append(_grouped_alert("presion_alta", maximum, outside, evaluated, timestamp, day_end))
    else:
        logger.info("Red %s: presión máxima sin evaluar (%s)", network_id, maximum["nota"])

    for a in batches:
        db.execute(
            text("""
            INSERT INTO alerts
                (network_id, node_id, type, severity, threshold_used, current_value,
                 description, suggested_action, origin, detail)
            VALUES (:mun, NULL, :tipo, :sev, :umbral, :valor, :desc, :accion, 'simulacion', CAST(:detalle AS JSONB))
        """),
            {
                "mun": network_id,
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

    return len(batches)


def simulate_network(
    network_code: str,
    duration_hours: int = 24,
    test_mode: bool = False,
    now: datetime | None = None,
    db: Session | None = None,
    incremental: bool = True,
) -> dict[str, Any]:
    """
    Runs the simulation of a network and stores the 24 h moving window.

    With ``incremental`` (default, F8) it only writes the hours of the window not yet stored,
    unless the model changed since the latest simulation (see `hours_to_write`). With ``db`` it
    writes in that session and does not commit (the transaction belongs to the caller); without it,
    it opens a task session that commits at the end or rolls back if something fails. In
    ``test_mode`` it does not touch the database.

    Raises:
        SimulationError: if the .inp or the network is missing or WNTR/DB fails. It no longer
            returns {'success': False}: Celery must see the failure to mark FAILURE and retry
            (audit R5).
    """
    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info(f"SIMULACION PARA: {network_code}")
    logger.info(f"Duracion: {duration_hours} horas | Modo test: {test_mode}")
    logger.info("=" * 60)

    inp_path = get_default_inp_path(network_code)
    if not inp_path.exists():
        raise SimulationError(f"Archivo .inp no encontrado: {inp_path}")

    window = compute_window(now or datetime.now(COL_TZ), duration_hours)
    logger.info(
        f"Ventana: {window['base'].isoformat()} +{duration_hours}h "
        f"(simulacion desde 00:00, offset {window['offset_horas']}h)"
    )

    try:
        if test_mode:
            return _simulate_and_save(None, network_code, inp_path, window, duration_hours, start_time)
        with _session(db) as session:
            return _simulate_and_save(session, network_code, inp_path, window, duration_hours, start_time, incremental)
    except SimulationError:
        raise
    except Exception as e:
        logger.error(f"Error en simulacion de {network_code}: {e}", exc_info=True)
        raise SimulationError(f"Simulacion de {network_code} fallo: {e}") from e


def _simulate_and_save(
    db: Session | None,
    network_code: str,
    inp_path: Path,
    window: dict[str, Any],
    duration_hours: int,
    start_time: datetime,
    incremental: bool = True,
) -> dict[str, Any]:
    """Simulates with WNTR and, if there is a session, stores the record, the results (the new hours) and alerts."""
    import wntr

    from api.services.networks import id_by_code

    base = window["base"]
    offset = window["offset_horas"]
    network_id = 1
    if db is not None:
        try:
            network_id = id_by_code(db, network_code)
        except ValueError as e:
            raise SimulationError(str(e)) from e

    sim_result = run_simulation(str(inp_path), window["duracion_sim_horas"])
    wn = sim_result["wn"]
    results = sim_result["results"]

    hours = [(base + timedelta(hours=h), extract_results(results, wn, offset + h)) for h in range(duration_hours)]

    simulation_id = 0
    total_records = 0
    alerts = 0
    writing = "sin_guardar"
    written_hours = 0
    if db is not None:
        fingerprint = _file_sha256(inp_path)
        saved_items = saved_hours(db, network_id, base, base + timedelta(hours=duration_hours))
        to_write, writing = hours_to_write(
            hours, saved_items, fingerprint, last_simulation_fingerprint(db, network_id), incremental
        )
        written_hours = len(to_write)
        simulation_id = create_simulation_record(
            db,
            network_id,
            base,
            duration_hours,
            str(inp_path),
            len(wn.junction_name_list),
            engine_version=wntr.__version__,
            extra_parameters={"modelo_sha256": fingerprint, "escritura": writing, "horas_escritas": written_hours},
        )
        total_records = save_results(db, network_id, simulation_id, to_write)
        alerts = check_alerts(db, network_id, base)
        # F24a: flow and direction per link for the map's animated flow
        from epanet.cartography import update_cartography

        update_cartography(
            db,
            network_id,
            simulation_id,
            wn,
            results,
            offset * 3600,
            (offset + duration_hours) * 3600,
            writing == "ventana_completa",
        )

    elapsed = (datetime.now() - start_time).total_seconds()
    result = {
        "success": True,
        "red": network_code,
        "red_id": network_id,
        "simulacion_id": simulation_id,
        "nodos": len(wn.junction_name_list),
        "registros": total_records,
        "escritura": writing,
        "horas_escritas": written_hours,
        "alertas": alerts,
        "duracion": duration_hours,
        "ventana_inicio": base.isoformat(),
        "tiempo_segundos": round(elapsed, 2),
        "test_mode": db is None,
    }
    logger.info(
        f"SIMULACION COMPLETADA: nodos={result['nodos']} "
        f"registros={result['registros']} ({writing}, {written_hours} h) alertas={alerts} t={elapsed:.2f}s"
    )
    return result


def simulate_all(duration_hours: int = 24, test_mode: bool = False) -> list[dict[str, Any]]:
    """Runs the simulation of every active network, each one in its own transaction."""
    from api.core.database import task_session

    with task_session() as db:
        networks = get_all_active_municipalities(db)

    logger.info(f"Redes a simular: {len(networks)}")

    results = []
    for network in networks:
        try:
            result = simulate_network(network["codigo"], duration_hours=duration_hours, test_mode=test_mode)
            results.append(result)
        except Exception as e:
            logger.error(f"Error simulando {network['codigo']}: {e}", exc_info=True)
            results.append({"success": False, "red": network["codigo"], "error": str(e)})

    return results
