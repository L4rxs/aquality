# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Measures the hourly simulation and the series queries (F8).

It creates a temporary network with the given ``.inp``, imports it and simulates the 24 h
window at a fixed hour ``T``. Then it simulates ``T + 1 h``, ``T + 2 h``… as the hourly
task does and, on each run, measures before committing:

- **rows written** in ``simulation_results`` (inserted + updated, difference of
  ``pg_stat_xact_user_tables`` before and after the run in the same transaction; with the
  partitioned table, its partitions are added up);
- **storing time** (``epanet.simulator.save_results``) and total time of the run.

Then it runs ``EXPLAIN`` on the platform's series queries over that network and reports
which partitions each one reads (``particiones``) and how many the planner discarded
(``Subplans Removed``).

It works the same with the code before F8 (no partitions, it rewrites the window) and
with F8: that is how they are compared. It deletes the temporary network at the end. The
data are simulations of test models: it does not touch real data.

Usage::

    python scripts/measure_partitioning.py epanet/modelos/red_cerete_profesional_v9/red_activa.inp
    python scripts/measure_partitioning.py tests/corpus/descargas/BWSN_Network_2.inp --continuar-desbalanceado
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import statistics
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("medir_particionado")

# Series queries of the platform (same filters as the services).
SERIES_QUERIES: dict[str, str] = {
    "serie_nodo_24h (red_hidraulica.serie_nodo)": """
        SELECT timestamp, pressure AS presion, demand AS demanda FROM simulation_results
         WHERE network_id = :m AND node_id = :n AND timestamp > :desde AND timestamp <= :hasta
         ORDER BY timestamp""",
    "ventana_alertas_24h (simulator.check_alertas)": """
        SELECT r.node_id AS nodo_id, MIN(r.pressure), MAX(r.pressure)
          FROM simulation_results r
          JOIN nodes n ON n.network_id = r.network_id AND n.id = r.node_id
         WHERE r.network_id = :m AND r.timestamp >= :desde AND r.timestamp < :hasta
           AND r.pressure IS NOT NULL AND n.type = 'junction'
         GROUP BY r.node_id""",
    "horas_guardadas_ventana (simulación incremental)": """
        SELECT DISTINCT timestamp FROM simulation_results
         WHERE network_id = :m AND timestamp >= :desde AND timestamp < :hasta""",
    "telemetria_10min (telemetry_tasks.agregar)": """
        SELECT network_id AS red_id, node_id AS nodo_id, sensor_type AS tipo_sensor, AVG(value) FROM telemetry_raw
         WHERE timestamp >= :hasta - INTERVAL '10 minutes' AND timestamp < :hasta AND data_quality = 'valido'
         GROUP BY network_id, node_id, sensor_type""",
    "mediciones_campo_mes (calibración)": """
        SELECT node_id AS nodo_id, pressure_mwc AS presion_mca FROM field_measurements
         WHERE network_id = :m AND measured_at >= :desde AND measured_at < :hasta""",
}


def _written_rows(db: Session) -> dict[str, int]:
    """Rows inserted and updated in simulation_results in the current transaction."""
    row = db.execute(
        text("""
        SELECT COALESCE(SUM(n_tup_ins), 0), COALESCE(SUM(n_tup_upd), 0)
          FROM pg_stat_xact_user_tables
         WHERE relname = 'simulation_results' OR relname LIKE 'simulation_results\\_p%'
    """)
    ).one()
    return {"insertadas": int(row[0]), "actualizadas": int(row[1]), "total": int(row[0]) + int(row[1])}


def _plan_partitions(plan: list[str]) -> dict[str, Any]:
    """Relations of the three tables that appear in the plan, and the discarded subplans."""
    read_items: set[str] = set()
    removed_items = 0
    for line in plan:
        for rel in re.findall(r" on ((?:simulation_results|telemetry_raw|field_measurements)\w*)", line):
            read_items.add(rel)
        m = re.search(r"Subplans Removed: (\d+)", line)
        if m:
            removed_items += int(m.group(1))
    return {"particiones": sorted(read_items), "subplanes_descartados": removed_items}


def explain_series(db: Session, network_id: int, node_id: str, until: datetime) -> dict[str, Any]:
    """EXPLAIN (ANALYZE) of the series queries over the network, with the partitions read."""
    params = {"m": network_id, "n": node_id, "desde": until - timedelta(hours=24), "hasta": until}
    output: dict[str, Any] = {}
    for name, sql in SERIES_QUERIES.items():
        plan = [r[0] for r in db.execute(text("EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) " + sql), params)]
        output[name] = {**_plan_partitions(plan), "plan": plan}
    return output


def _existing_partitions(db: Session) -> dict[str, int]:
    rows = db.execute(
        text("""
        SELECT p.relname, COUNT(i.inhrelid)
          FROM pg_class p LEFT JOIN pg_inherits i ON i.inhparent = p.oid
         WHERE p.relname IN ('simulation_results', 'telemetry_raw', 'field_measurements')
         GROUP BY p.relname
    """)
    ).all()
    return {r[0]: int(r[1]) for r in rows}


def measure(path: Path, hours: int, continue_unbalanced: bool) -> dict[str, Any]:
    """Imports the network into a temporary one, simulates T and the next ``hours`` and measures."""
    import epanet.simulator as simulator
    from api.core.connection import build_engine
    from api.core.database import SessionLocal
    from api.services.ingestion.reader import read_inp
    from epanet.importer import import_network
    from scripts.migrations import owner_url

    owner = build_engine(owner_url())
    content = path.read_bytes()
    if continue_unbalanced:
        inp_text = content.decode("utf-8", errors="replace")
        inp_text = "\n".join(
            "Unbalanced Continue 10" if ln.strip().lower().startswith("unbalanced") else ln
            for ln in inp_text.splitlines()
        )
        content = inp_text.encode("utf-8")
    parsed = read_inp(content)
    r: dict[str, Any] = {"archivo": path.name, "horas_medidas": hours}
    if continue_unbalanced:
        r["nota"] = "Copia con UNBALANCED CONTINUE 10 (el original tiene UNBALANCED STOP)"

    code = f"medicion_f8_{int(time.time())}"
    save_times: list[float] = []
    original_save = simulator.save_results

    def save_measured(*args: Any, **kwargs: Any) -> int:
        t0 = time.perf_counter()
        try:
            return original_save(*args, **kwargs)
        finally:
            save_times.append(time.perf_counter() - t0)

    with tempfile.TemporaryDirectory(prefix="aq_medir_f8_") as tmp:
        folder = Path(tmp) / code
        folder.mkdir()
        file = folder / "red_activa.inp"
        file.write_text(parsed.wntr_text, encoding="utf-8")
        original_path = simulator.get_default_inp_path
        simulator.get_default_inp_path = lambda c: Path(tmp) / c / "red_activa.inp"  # type: ignore[assignment]
        simulator.save_results = save_measured  # type: ignore[assignment]
        db = SessionLocal()
        network_id = None
        try:
            network_id = db.execute(
                text("INSERT INTO networks (code, name, is_active) VALUES (:c, :n, TRUE) RETURNING id"),
                {"c": code, "n": f"Medición F8 {path.stem}"},
            ).scalar_one()
            db.commit()
            import_network(str(file), code, recreate=True, db=db)
            db.commit()
            r["nodos"] = db.execute(
                text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": network_id}
            ).scalar_one()

            t_base = datetime.now(simulator.COL_TZ).replace(minute=30, second=0, microsecond=0)
            runs = []
            for k in range(hours + 1):
                save_times.clear()
                # Read before and after in the same transaction: the view may carry counts of earlier transactions not
                # flushed yet.
                previous_items = _written_rows(db)
                t0 = time.perf_counter()
                sim = simulator.simulate_network(code, now=t_base + timedelta(hours=k), db=db)
                total = time.perf_counter() - t0
                written = {k2: v - previous_items[k2] for k2, v in _written_rows(db).items()}
                db.commit()
                runs.append(
                    {
                        "corrida": "inicial (ventana completa)" if k == 0 else f"horaria +{k} h",
                        "filas_escritas": written,
                        "registros_informados": sim.get("registros"),
                        "guardado_s": round(sum(save_times), 3),
                        "total_s": round(total, 3),
                    }
                )
            r["corridas"] = runs
            hourly_runs = runs[1:]
            if hourly_runs:
                r["mediana_horaria"] = {
                    "filas_escritas": statistics.median(c["filas_escritas"]["total"] for c in hourly_runs),
                    "guardado_s": round(statistics.median(c["guardado_s"] for c in hourly_runs), 3),
                    "total_s": round(statistics.median(c["total_s"] for c in hourly_runs), 3),
                }
            # Only the owner can: for anybody else PostgreSQL skips it with a warning
            with owner.begin() as conn:
                conn.execute(text("ANALYZE simulation_results"))
            node = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :m AND type = 'junction' ORDER BY id LIMIT 1"),
                {"m": network_id},
            ).scalar_one()
            until = t_base.replace(minute=0) + timedelta(hours=hours)
            r["explain"] = explain_series(db, network_id, node, until)
            r["particiones_por_tabla"] = _existing_partitions(db)
            db.rollback()
        finally:
            simulator.get_default_inp_path = original_path  # type: ignore[assignment]
            simulator.save_results = original_save  # type: ignore[assignment]
            db.rollback()
            if network_id is not None:
                for table in (
                    "simulation_results",
                    "alerts",
                    "simulations",
                    "nodes",
                    "pipes",
                    "demand_patterns",
                ):
                    db.execute(text(f"DELETE FROM {table} WHERE network_id = :m"), {"m": network_id})  # noqa: S608
                db.execute(text("DELETE FROM networks WHERE id = :m"), {"m": network_id})
                db.commit()
            db.close()
            owner.dispose()
    return r


def main(argv: list[str]) -> int:
    """Entry point: prints the JSON of the measurement."""
    logging.basicConfig(level=logging.WARNING)
    p = argparse.ArgumentParser(description="Mide la simulación horaria y las consultas de series (F8)")
    p.add_argument("inp", type=Path)
    p.add_argument("--horas", type=int, default=3, help="Corridas horarias después de la inicial (por defecto 3)")
    p.add_argument("--continuar-desbalanceado", action="store_true", help="Medir una copia con UNBALANCED CONTINUE 10")
    p.add_argument("--sin-planes", action="store_true", help="No incluir los planes completos en la salida")
    args = p.parse_args(argv)
    result = measure(args.inp, args.horas, args.continuar_desbalanceado)
    if args.sin_planes:
        for e in result.get("explain", {}).values():
            e.pop("plan", None)
    sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
