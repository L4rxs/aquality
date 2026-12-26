# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Hydraulic confidence per node (week 2 — answer to MinVivienda).

Levels (verifiable evidence, recomputed on each event):
  N3 validado_campo        physical measurement compared with the simulation of its same
                           hour in the last VALIDATION_WINDOW_DAYS
  N2 calibrado_facturacion node adjusted in an APPROVED calibration
  N1 simulado              has simulation results in the last SIMULATION_WINDOW_HOURS
  N0 topologia             imported, without a recent simulation

Uncertainty band (estimated minimum/maximum pressure): p05–p95 interval of a reproducible
Monte Carlo (fixed seed) that perturbs the roughness C of every pipe and the base demand of
each node. The assumptions are stored with the band (`band_assumptions`) and exposed by the
API: the band is an estimate of the model's sensitivity, NOT a measurement.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import UTC, datetime
from typing import Any

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

LEVELS = {
    0: "topologia",
    1: "simulado",
    2: "calibrado_facturacion",
    3: "validado_campo",
}

SIMULATION_WINDOW_HOURS = 48
VALIDATION_WINDOW_DAYS = 90

# Monte Carlo assumptions (documented; the engineer can adjust them)
MC_SAMPLES = 30
MC_SEED = 20260
MC_C_VARIATION = 0.15  # C Hazen-Williams uniforme ±15 %
MC_DEMAND_VARIATION = {  # relative deviation of the base demand per level
    0: 0.20,
    1: 0.20,
    2: 0.08,
    3: 0.08,
}


def recompute_levels(db: Session, network_id: int) -> dict[str, int]:
    """
    Recomputes the N0–N3 level of every active node of the network (SQL only, cheap: called
    after each simulation, approval or measurement). It does not touch the Monte Carlo band
    already computed.

    F11: N2 and N3 only count for the active version of the model
    (``networks.model_version_id``): the approved calibration must have produced that version
    and the measurement must have been compared against it. Replacing or reloading the network
    invalidates them until it is calibrated or measured again.
    """
    db.execute(
        text("""
            WITH network AS (
                SELECT model_version_id AS mv FROM networks WHERE id = :m
            ),
            evidence AS (
                SELECT
                    n.network_id,
                    n.id AS node_id,
                    network.mv,
                    sim.ult_sim,
                    cal.cal_id,
                    med.med_id,
                    med.measured_at AS ult_val,
                    med.delta_mwc
                FROM nodes n
                CROSS JOIN network
                LEFT JOIN LATERAL (
                    SELECT MAX(r.timestamp) AS ult_sim
                    FROM simulation_results r
                    WHERE r.network_id = n.network_id AND r.node_id = n.id
                ) sim ON true
                LEFT JOIN LATERAL (
                    SELECT c.id AS cal_id
                    FROM adjusted_nodes na
                    JOIN calibrations c ON c.id = na.calibration_id
                    WHERE c.network_id = n.network_id AND na.node_id = n.id
                      AND c.status = 'aprobado'
                      -- F11: N2 solo si la calibración produjo la versión activa del modelo
                      AND (network.mv IS NULL OR c.model_version_id = network.mv)
                    ORDER BY c.approved_at DESC NULLS LAST
                    LIMIT 1
                ) cal ON true
                LEFT JOIN LATERAL (
                    SELECT m.id AS med_id, m.measured_at, m.delta_mwc
                    FROM field_measurements m
                    WHERE m.network_id = n.network_id AND m.node_id = n.id
                      AND m.simulated_pressure_mwc IS NOT NULL
                      AND m.measured_at > NOW() - make_interval(days => :validation_days)
                      -- F11: N3 solo con mediciones comparadas contra la versión activa
                      AND (network.mv IS NULL OR m.model_version_id = network.mv)
                    ORDER BY m.measured_at DESC
                    LIMIT 1
                ) med ON true
                WHERE n.network_id = :m AND n.is_active = TRUE
            ),
            clasif AS (
                SELECT *,
                    CASE
                        WHEN med_id IS NOT NULL THEN 3
                        WHEN cal_id IS NOT NULL THEN 2
                        WHEN ult_sim IS NOT NULL
                             AND ult_sim > NOW() - make_interval(hours => :simulation_hours) THEN 1
                        ELSE 0
                    END AS level
                FROM evidence
            )
            INSERT INTO node_confidence (
                network_id, node_id, level, confidence_level, last_simulation,
                calibration_id, measurement_id, last_validation, delta_mwc, model_version_id, updated_at
            )
            SELECT network_id, node_id, level,
                   CASE level WHEN 3 THEN 'validado_campo' WHEN 2 THEN 'calibrado_facturacion'
                              WHEN 1 THEN 'simulado' ELSE 'topologia' END,
                   ult_sim, cal_id, med_id, ult_val, delta_mwc, mv, NOW()
            FROM clasif
            ON CONFLICT (network_id, node_id) DO UPDATE SET
                level = EXCLUDED.level,
                confidence_level = EXCLUDED.confidence_level,
                last_simulation = EXCLUDED.last_simulation,
                calibration_id = EXCLUDED.calibration_id,
                measurement_id = EXCLUDED.measurement_id,
                last_validation = EXCLUDED.last_validation,
                delta_mwc = EXCLUDED.delta_mwc,
                model_version_id = EXCLUDED.model_version_id,
                updated_at = NOW()
        """),
        {"m": network_id, "validation_days": VALIDATION_WINDOW_DAYS, "simulation_hours": SIMULATION_WINDOW_HOURS},
    )
    # Nodes that no longer exist or are inactive must not keep a level
    db.execute(
        text("""
            DELETE FROM node_confidence c
            WHERE c.network_id = :m
              AND NOT EXISTS (SELECT 1 FROM nodes n WHERE n.network_id = c.network_id
                              AND n.id = c.node_id AND n.is_active = TRUE)
        """),
        {"m": network_id},
    )
    db.commit()
    return levels_summary(db, network_id)["conteo"]


def levels_summary(db: Session, network_id: int) -> dict:
    rows = db.execute(
        text("""
            SELECT level, COUNT(*) FROM node_confidence
            WHERE network_id = :m GROUP BY level
        """),
        {"m": network_id},
    ).fetchall()
    count_value = {LEVELS[i]: 0 for i in range(4)}
    for level, n in rows:
        count_value[LEVELS[int(level)]] = int(n)
    total = sum(count_value.values())
    meta = db.execute(
        text("""
            SELECT MAX(updated_at),
                   (ARRAY_AGG(band_assumptions) FILTER (WHERE band_assumptions IS NOT NULL))[1]
            FROM node_confidence WHERE network_id = :m
        """),
        {"m": network_id},
    ).fetchone()
    return {
        "red_id": network_id,
        "total_nodos": total,
        "conteo": count_value,
        "porcentaje": {k: (round(100.0 * v / total, 1) if total else 0.0) for k, v in count_value.items()},
        "porcentaje_validado_campo": round(100.0 * count_value["validado_campo"] / total, 1) if total else 0.0,
        "calculado_en": meta[0].isoformat() if meta and meta[0] else None,
        "supuestos_banda": meta[1] if meta else None,
    }


# F24d (D-M2b-4): time budget of the Monte Carlo. The task's soft limit is 270 s; past the budget the samples already
# done are closed (if there are at least MC_SAMPLES_MIN) and the assumptions say so. A sample is never made up.
MC_BUDGET_S = float(os.getenv("CONFIANZA_PRESUPUESTO_S", "200"))
MC_SAMPLES_MIN = 10
# Version of the method: part of the fingerprint; if it changes, the band is recomputed.
MC_VERSION = "f24d-toolkit-1"
PSI_TO_MWC = 0.703070


def band_fingerprint(inp_path: str, levels: dict[str, int], samples: int, seed: int, target_hour: int | None) -> str:
    """Fingerprint of everything that determines the band (F24d, D-M2b-4).

    The Monte Carlo is reproducible (fixed seed): with the same model, the same demand change
    per node and the same parameters it gives the same band. The periodic simulation enqueued
    it every hour for each network; with the fingerprint, it is not repeated if nothing changed.
    """
    import hashlib

    h = hashlib.sha256()
    with open(inp_path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    variation = sorted((str(n), MC_DEMAND_VARIATION.get(int(v), 0.20)) for n, v in levels.items())
    h.update(
        json.dumps([MC_VERSION, samples, seed, target_hour, MC_C_VARIATION, variation], separators=(",", ":")).encode()
    )
    return h.hexdigest()


class _ToolkitNetwork:
    """The network opened only once in the EPANET 2.2 toolkit (F24d, D-M2b-4).

    Before, each sample wrote the .inp, ran EPANET as a whole simulation process and read the
    complete binary with pandas (40 % of the time was writing and reading). Here each sample
    changes the roughness and the demand in memory and advances the hydraulics only up to the
    reference hour.
    """

    def __init__(self, inp_path: str, directory: str) -> None:
        from wntr.epanet import toolkit
        from wntr.epanet.util import EN

        self.EN = EN
        self.en = toolkit.ENepanet(version=2.2)
        self.en.ENopen(inp_path, os.path.join(directory, "mc.rpt"), os.path.join(directory, "mc.bin"))
        # Units of the file: with flows in US units the pressure comes out in psi
        self.pressure_factor = PSI_TO_MWC if self.en.ENgetflowunits() <= 4 else 1.0
        self.en.ENopenH()

    def junction_indices(self, names: list[str]) -> list[int]:
        return [self.en.ENgetnodeindex(n) for n in names]

    def pipe_indices(self, names: list[str]) -> list[int]:
        return [self.en.ENgetlinkindex(n) for n in names]

    def roughness(self, i: int) -> float:
        return float(self.en.ENgetlinkvalue(i, self.EN.ROUGHNESS))

    def set_roughness(self, i: int, v: float) -> None:
        self.en.ENsetlinkvalue(i, self.EN.ROUGHNESS, v)

    def demand(self, i: int) -> float:
        return float(self.en.ENgetnodevalue(i, self.EN.BASEDEMAND))

    def set_demand(self, i: int, v: float) -> None:
        self.en.ENsetnodevalue(i, self.EN.BASEDEMAND, v)

    def run_block(self, junctions: list[int], until_s: int, hourly: bool = False) -> dict[int, np.ndarray]:
        """Hydraulics from 0 to ``until_s``; pressures (mwc) at that time or at each whole hour."""
        en, EN = self.en, self.EN
        en.ENinitH(0)
        en.errcodelist = []
        output: dict[int, np.ndarray] = {}
        while True:
            t = en.ENrunH()
            if t > until_s:
                break
            if (hourly and t % 3600 == 0) or t == until_s:
                output[t] = (
                    np.fromiter(
                        (en.ENgetnodevalue(i, EN.PRESSURE) for i in junctions), dtype=float, count=len(junctions)
                    )
                    * self.pressure_factor
                )
            if t >= until_s or en.ENnextH() <= 0:
                break
        return output

    def close(self) -> None:
        try:
            self.en.ENcloseH()
        finally:
            self.en.ENclose()


def compute_montecarlo_band(
    inp_path: str,
    levels: dict[str, int],
    samples: int = MC_SAMPLES,
    seed: int = MC_SEED,
    target_hour: int | None = None,
    budget_s: float | None = None,
) -> dict:
    """
    p05–p95 pressure band per node at the model's peak hour.

    - Peak hour: the one with the lowest average node pressure in the base run. With
      ``target_hour`` (0–23, F12: planned time of a field visit) that hour of the pattern is
      used instead of the peak.
    - Each sample: C of each pipe × U(1−vC, 1+vC); base demand of each node × N(1, vD(level))
      truncated at 0. Simulates up to the peak hour.
    - F24d: with the EPANET toolkit on the network opened once, a time budget (``budget_s``) and
      the time of each stage in ``etapas_s``.
    Returns {node: (p05, p95, reference)} and the assumptions used.
    """
    import time

    import wntr

    from epanet.simulator import adjust_times

    t0 = time.perf_counter()
    stages: dict[str, float] = {}
    budget = MC_BUDGET_S if budget_s is None else budget_s
    wn = wntr.network.WaterNetworkModel(inp_path)
    adjust_times(wn, 24)  # F25: model time steps, hourly results
    wn.options.time.duration = 24 * 3600
    junctions = list(wn.junction_name_list)
    pipes = list(wn.pipe_name_list)
    nodes = list(wn.node_name_list)
    toolkit_log = logging.getLogger("wntr.epanet.toolkit")
    log_level = toolkit_log.level
    with tempfile.TemporaryDirectory(prefix="aq_mc_") as d:
        path = os.path.join(d, "mc.inp")
        wntr.network.write_inpfile(wn, path, version=2.2)
        del wn
        stages["lectura"] = round(time.perf_counter() - t0, 3)
        # EPANET's warnings (negative pressures) appear at every step: they are not repeated here
        toolkit_log.setLevel(logging.ERROR)
        network = _ToolkitNetwork(path, d)
        try:
            t = time.perf_counter()
            ix_nodes = network.junction_indices(nodes)
            pos = {n: k for k, n in enumerate(nodes)}
            junction_positions = np.array([pos[j] for j in junctions], dtype=int)
            base = network.run_block(ix_nodes, 24 * 3600, hourly=True)
            if target_hour is not None:
                if not 0 <= int(target_hour) <= 23:
                    raise ValueError("hora_objetivo debe estar entre 0 y 23")
                t_peak = int(target_hour) * 3600
                if t_peak not in base:
                    raise ValueError(f"La simulación base no tiene la hora {target_hour}")
            else:
                t_peak = min(
                    base,
                    key=lambda k: (float(base[k][junction_positions].mean()) if len(junction_positions) else 0.0, k),
                )
            peak_hour = t_peak // 3600
            reference = base[t_peak]
            stages["base"] = round(time.perf_counter() - t, 3)

            ix_pipe = network.pipe_indices(pipes)
            c_orig = [network.roughness(i) for i in ix_pipe]
            ix_jun = network.junction_indices(junctions)
            d_orig = [
                (i, network.demand(i), MC_DEMAND_VARIATION.get(levels.get(j, 1), 0.20))
                for i, j in zip(ix_jun, junctions, strict=True)
            ]

            rng = np.random.default_rng(seed)
            values: list[np.ndarray] = []
            failed_items = 0
            time_cutoff = False
            logger.info(
                "[CONFIANZA] Monte Carlo de %s: %s muestras hasta la hora %s (%s nudos, presupuesto %.0f s)",
                inp_path,
                samples,
                peak_hour,
                len(junctions),
                budget,
            )
            t = time.perf_counter()
            for k in range(samples):
                if k >= MC_SAMPLES_MIN and time.perf_counter() - t0 > budget:
                    time_cutoff = True
                    logger.warning(
                        "[CONFIANZA] Presupuesto de %.0f s agotado: banda con %s de %s muestras",
                        budget,
                        k,
                        samples,
                    )
                    break
                if k and k % 5 == 0:
                    logger.info("[CONFIANZA] Monte Carlo: %s/%s muestras", k, samples)
                # Same order of random numbers as before F24d: pipes, then nodes
                for i, c0 in zip(ix_pipe, c_orig, strict=True):
                    network.set_roughness(i, c0 * rng.uniform(1 - MC_C_VARIATION, 1 + MC_C_VARIATION))
                for i, d0, sd in d_orig:
                    network.set_demand(i, max(0.0, d0 * rng.normal(1.0, sd)))
                try:
                    r = network.run_block(ix_nodes, t_peak)
                    if t_peak in r:
                        values.append(r[t_peak])
                    else:
                        failed_items += 1
                except Exception as exc:  # a sample EPANET cannot solve is not made up
                    failed_items += 1
                    logger.warning("[CONFIANZA] Muestra Monte Carlo fallida: %s", exc, exc_info=True)
            stages["muestras"] = round(time.perf_counter() - t, 3)
        finally:
            network.close()
            toolkit_log.setLevel(log_level)

    band = {}
    if len(values) >= 2:
        matrix = np.vstack(values)
        p05 = np.percentile(matrix, 5, axis=0)
        p95 = np.percentile(matrix, 95, axis=0)
        band = {n: (float(p05[k]), float(p95[k]), float(reference[k])) for k, n in enumerate(nodes)}
    stages["total"] = round(time.perf_counter() - t0, 3)

    assumptions = {
        "metodo": "montecarlo",
        "muestras": len(values) + failed_items,
        "muestras_pedidas": samples,
        "muestras_fallidas": failed_items,
        "semilla": seed,
        "percentiles": [5, 95],
        "variacion_rugosidad_c": MC_C_VARIATION,
        "variacion_demanda_por_nivel": {LEVELS[k]: v for k, v in MC_DEMAND_VARIATION.items()},
        "hora_referencia": peak_hour,
        "criterio_hora": "hora_objetivo" if target_hour is not None else "hora_pico",
        "nota": "Banda de sensibilidad del modelo bajo los supuestos indicados; no es una medición.",
    }
    if time_cutoff:
        assumptions["corte_por_tiempo"] = (
            f"Se cerró con {len(values) + failed_items} de {samples} muestras al agotar el presupuesto de "
            f"{budget:.0f} s."
        )
    logger.info("[CONFIANZA] Monte Carlo terminado: etapas (s) %s", stages)
    return {"banda": band, "hora_referencia": peak_hour, "supuestos": assumptions, "etapas_s": stages}


_BAND_COLUMNS = (("n", "text"), ("pmin", "float8"), ("pmax", "float8"), ("ref", "float8"))


def save_band(db: Session, network_id: int, result: dict) -> int:
    """Stores each node's p05–p95 band with COPY + a single UPDATE (F27 step 0A).

    With 4,800 nodes, one UPDATE per row took 2.7 s; this way, tenths of a second.
    """
    from api.core.bulk_copy import copy_rows, create_temp_table

    band = result["banda"]
    if not band:
        return 0
    create_temp_table(db, "_carga_banda", _BAND_COLUMNS)
    copy_rows(
        db,
        "_carga_banda",
        _BAND_COLUMNS,
        ((n, round(v[0], 4), round(v[1], 4), round(v[2], 4)) for n, v in band.items()),
    )
    db.execute(
        text("""
            UPDATE node_confidence c SET
                estimated_min_pressure = b.pmin, estimated_max_pressure = b.pmax,
                reference_pressure = b.ref, reference_hour = :h,
                band_assumptions = CAST(:sup AS JSONB)
              FROM _carga_banda b
             WHERE c.network_id = :m AND c.node_id = b.n
        """),
        {"m": network_id, "h": result["hora_referencia"], "sup": json.dumps(result["supuestos"])},
    )
    db.commit()
    return len(band)


def _saved_fingerprint(db: Session, network_id: int) -> str | None:
    """Fingerprint of the stored band if EVERY node with a level has it; otherwise ``None``."""
    row = db.execute(
        text("""
            SELECT COUNT(*) FILTER (WHERE estimated_min_pressure IS NULL) AS without_band,
                   MIN(band_assumptions->>'huella') AS h1, MAX(band_assumptions->>'huella') AS h2
              FROM node_confidence WHERE network_id = :m
        """),
        {"m": network_id},
    ).fetchone()
    if not row or row[0] or row[1] is None or row[1] != row[2]:
        return None
    return str(row[1])


def recompute_confidence(
    db: Session,
    network_id: int,
    inp_path: str | None = None,
    with_band: bool = True,
    samples: int = MC_SAMPLES,
) -> dict:
    """Levels + (optional) Monte Carlo band of the active model.

    F24d (D-M2b-4): measures each stage (``etapas_s``), does not repeat the Monte Carlo if the
    fingerprint of the model and the assumptions did not change (it is reproducible: it would
    give the same band) and does not leave a transaction open while it simulates (it used to
    stay "idle in transaction" for several minutes with the table locked).
    """
    import time

    t0 = time.perf_counter()
    count_value = recompute_levels(db, network_id)
    stages: dict[str, Any] = {"niveles": round(time.perf_counter() - t0, 3)}
    bands = 0
    current_band = False
    if with_band and inp_path and os.path.exists(inp_path):
        levels: dict[Any, Any] = {
            row[0]: row[1]
            for row in db.execute(
                text("SELECT node_id, level FROM node_confidence WHERE network_id = :m"),
                {"m": network_id},
            ).fetchall()
        }
        fingerprint = band_fingerprint(inp_path, levels, samples, MC_SEED, None)
        saved = _saved_fingerprint(db, network_id)
        # Close the read transaction before the minutes of simulation
        db.commit()
        if saved == fingerprint:
            current_band = True
            logger.info("[CONFIANZA] red=%s: banda vigente (mismo modelo y supuestos), no se repite", network_id)
        else:
            result = compute_montecarlo_band(inp_path, levels, samples=samples)
            result["supuestos"]["huella"] = fingerprint
            stages["montecarlo"] = result.get("etapas_s")
            t = time.perf_counter()
            bands = save_band(db, network_id, result)
            stages["guardar"] = round(time.perf_counter() - t, 3)
    stages["total"] = round(time.perf_counter() - t0, 3)
    return {
        "red_id": network_id,
        "conteo": count_value,
        "nodos_con_banda": bands,
        "banda_vigente": current_band,
        "etapas_s": stages,
        "calculado_en": datetime.now(UTC).isoformat(),
    }
