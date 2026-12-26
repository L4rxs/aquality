# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Mide la simulación horaria y las consultas de series (F8).

Crea una red temporal con el ``.inp`` indicado, la importa y simula la ventana
de 24 h a una hora fija ``T``. Luego simula ``T + 1 h``, ``T + 2 h``… como lo
hace la tarea horaria y, en cada corrida, mide antes de confirmar:

- **filas escritas** en ``simulation_results`` (insertadas + actualizadas,
  diferencia de ``pg_stat_xact_user_tables`` antes y después de la corrida en
  la misma transacción; con la tabla particionada se suman sus particiones);
- **tiempo de guardado** (``epanet.simulator.guardar_resultados``) y tiempo
  total de la corrida.

Después corre ``EXPLAIN`` de las consultas de series de la plataforma sobre
esa red e informa qué particiones lee cada una (``particiones``) y cuántas
descartó el planificador (``Subplans Removed``).

Sirve igual con el código anterior a F8 (sin particiones, reescribe la
ventana) y con el de F8: así se comparan. Al terminar borra la red temporal.
Los datos son simulaciones de modelos de prueba: no toca datos reales.

Uso::

    python scripts/medir_particionado.py epanet/modelos/red_cerete_profesional_v9/red_activa.inp
    python scripts/medir_particionado.py tests/corpus/descargas/BWSN_Network_2.inp --continuar-desbalanceado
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

# Consultas de series de la plataforma (mismos filtros que los servicios).
CONSULTAS_SERIES: dict[str, str] = {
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


def _filas_escritas(db: Session) -> dict[str, int]:
    """Filas insertadas y actualizadas en simulation_results en la transacción actual."""
    fila = db.execute(
        text("""
        SELECT COALESCE(SUM(n_tup_ins), 0), COALESCE(SUM(n_tup_upd), 0)
          FROM pg_stat_xact_user_tables
         WHERE relname = 'simulation_results' OR relname LIKE 'simulation_results\\_p%'
    """)
    ).one()
    return {"insertadas": int(fila[0]), "actualizadas": int(fila[1]), "total": int(fila[0]) + int(fila[1])}


def _particiones_del_plan(plan: list[str]) -> dict[str, Any]:
    """Relaciones de las tres tablas que aparecen en el plan y los subplanes descartados."""
    leidas: set[str] = set()
    removidos = 0
    for linea in plan:
        for rel in re.findall(r" on ((?:simulation_results|telemetry_raw|field_measurements)\w*)", linea):
            leidas.add(rel)
        m = re.search(r"Subplans Removed: (\d+)", linea)
        if m:
            removidos += int(m.group(1))
    return {"particiones": sorted(leidas), "subplanes_descartados": removidos}


def explicar_series(db: Session, red_id: int, nodo_id: str, hasta: datetime) -> dict[str, Any]:
    """EXPLAIN (ANALYZE) de las consultas de series sobre la red, con las particiones leídas."""
    params = {"m": red_id, "n": nodo_id, "desde": hasta - timedelta(hours=24), "hasta": hasta}
    salida: dict[str, Any] = {}
    for nombre, sql in CONSULTAS_SERIES.items():
        plan = [r[0] for r in db.execute(text("EXPLAIN (ANALYZE, COSTS OFF, TIMING OFF) " + sql), params)]
        salida[nombre] = {**_particiones_del_plan(plan), "plan": plan}
    return salida


def _particiones_existentes(db: Session) -> dict[str, int]:
    filas = db.execute(
        text("""
        SELECT p.relname, COUNT(i.inhrelid)
          FROM pg_class p LEFT JOIN pg_inherits i ON i.inhparent = p.oid
         WHERE p.relname IN ('simulation_results', 'telemetry_raw', 'field_measurements')
         GROUP BY p.relname
    """)
    ).all()
    return {r[0]: int(r[1]) for r in filas}


def medir(ruta: Path, horas: int, continuar_desbalanceado: bool) -> dict[str, Any]:
    """Importa la red en una red temporal, simula T y las ``horas`` siguientes y mide."""
    import epanet.simulator as simulador
    from api.core.database import SessionLocal
    from api.services.ingesta.lector import leer_inp
    from epanet.importer import importar

    contenido = ruta.read_bytes()
    if continuar_desbalanceado:
        texto_inp = contenido.decode("utf-8", errors="replace")
        texto_inp = "\n".join(
            "Unbalanced Continue 10" if ln.strip().lower().startswith("unbalanced") else ln
            for ln in texto_inp.splitlines()
        )
        contenido = texto_inp.encode("utf-8")
    leido = leer_inp(contenido)
    r: dict[str, Any] = {"archivo": ruta.name, "horas_medidas": horas}
    if continuar_desbalanceado:
        r["nota"] = "Copia con UNBALANCED CONTINUE 10 (el original tiene UNBALANCED STOP)"

    codigo = f"medicion_f8_{int(time.time())}"
    tiempos_guardado: list[float] = []
    original_guardar = simulador.guardar_resultados

    def guardar_medido(*args: Any, **kwargs: Any) -> int:
        t0 = time.perf_counter()
        try:
            return original_guardar(*args, **kwargs)
        finally:
            tiempos_guardado.append(time.perf_counter() - t0)

    with tempfile.TemporaryDirectory(prefix="aq_medir_f8_") as tmp:
        carpeta = Path(tmp) / codigo
        carpeta.mkdir()
        archivo = carpeta / "red_activa.inp"
        archivo.write_text(leido.texto_wntr, encoding="utf-8")
        original_ruta = simulador.get_default_inp_path
        simulador.get_default_inp_path = lambda c: Path(tmp) / c / "red_activa.inp"  # type: ignore[assignment]
        simulador.guardar_resultados = guardar_medido  # type: ignore[assignment]
        db = SessionLocal()
        red_id = None
        try:
            red_id = db.execute(
                text("INSERT INTO networks (code, name, is_active) VALUES (:c, :n, TRUE) RETURNING id"),
                {"c": codigo, "n": f"Medición F8 {ruta.stem}"},
            ).scalar_one()
            db.commit()
            importar(str(archivo), codigo, recreate=True, db=db)
            db.commit()
            r["nodos"] = db.execute(
                text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": red_id}
            ).scalar_one()

            t_base = datetime.now(simulador.COL_TZ).replace(minute=30, second=0, microsecond=0)
            corridas = []
            for k in range(horas + 1):
                tiempos_guardado.clear()
                # Lectura antes y después en la misma transacción: la vista puede
                # traer conteos aún no volcados de transacciones anteriores.
                previas = _filas_escritas(db)
                t0 = time.perf_counter()
                sim = simulador.simulate_red(codigo, now=t_base + timedelta(hours=k), db=db)
                total = time.perf_counter() - t0
                escritas = {k2: v - previas[k2] for k2, v in _filas_escritas(db).items()}
                db.commit()
                corridas.append(
                    {
                        "corrida": "inicial (ventana completa)" if k == 0 else f"horaria +{k} h",
                        "filas_escritas": escritas,
                        "registros_informados": sim.get("registros"),
                        "guardado_s": round(sum(tiempos_guardado), 3),
                        "total_s": round(total, 3),
                    }
                )
            r["corridas"] = corridas
            horarias = corridas[1:]
            if horarias:
                r["mediana_horaria"] = {
                    "filas_escritas": statistics.median(c["filas_escritas"]["total"] for c in horarias),
                    "guardado_s": round(statistics.median(c["guardado_s"] for c in horarias), 3),
                    "total_s": round(statistics.median(c["total_s"] for c in horarias), 3),
                }
            db.execute(text("ANALYZE simulation_results"))
            nodo = db.execute(
                text("SELECT id FROM nodes WHERE network_id = :m AND type = 'junction' ORDER BY id LIMIT 1"),
                {"m": red_id},
            ).scalar_one()
            hasta = t_base.replace(minute=0) + timedelta(hours=horas)
            r["explain"] = explicar_series(db, red_id, nodo, hasta)
            r["particiones_por_tabla"] = _particiones_existentes(db)
            db.rollback()
        finally:
            simulador.get_default_inp_path = original_ruta  # type: ignore[assignment]
            simulador.guardar_resultados = original_guardar  # type: ignore[assignment]
            db.rollback()
            if red_id is not None:
                for tabla in (
                    "simulation_results",
                    "alertas",
                    "simulations",
                    "nodes",
                    "pipes",
                    "demand_patterns",
                ):
                    db.execute(text(f"DELETE FROM {tabla} WHERE network_id = :m"), {"m": red_id})  # noqa: S608
                db.execute(text("DELETE FROM networks WHERE id = :m"), {"m": red_id})
                db.commit()
            db.close()
    return r


def main(argv: list[str]) -> int:
    """Punto de entrada: imprime el JSON de la medición."""
    logging.basicConfig(level=logging.WARNING)
    p = argparse.ArgumentParser(description="Mide la simulación horaria y las consultas de series (F8)")
    p.add_argument("inp", type=Path)
    p.add_argument("--horas", type=int, default=3, help="Corridas horarias después de la inicial (por defecto 3)")
    p.add_argument("--continuar-desbalanceado", action="store_true", help="Medir una copia con UNBALANCED CONTINUE 10")
    p.add_argument("--sin-planes", action="store_true", help="No incluir los planes completos en la salida")
    args = p.parse_args(argv)
    resultado = medir(args.inp, args.horas, args.continuar_desbalanceado)
    if args.sin_planes:
        for e in resultado.get("explain", {}).values():
            e.pop("plan", None)
    sys.stdout.write(json.dumps(resultado, indent=2, ensure_ascii=False, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
