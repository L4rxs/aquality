# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Read-only Celery tasks launched by Aquality tools (E2a, ``G-E2-07``).

Both tasks inherit ``TrackedTask`` (configured as ``task_cls`` on ``celery_app``), run strictly
on a temporary copy of the active ``.inp`` acquired under ``pg_advisory_xact_lock``, and never
write hydraulic results, bands or changes back to business tables or ``red_activa.inp``.
"""

from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import text

from api.core.database import task_session
from api.services import confidence, documents
from api.services.regulatory import RegulatoryService
from api.tasks.active_model import active_path
from core.celery_app import celery_app

logger = logging.getLogger(__name__)


def _copy_active_inp(network_id: int, tmpdir: str) -> tuple[str, dict[str, Any]]:
    """Copies the active ``.inp`` of ``network_id`` under ``pg_advisory_xact_lock`` into ``tmpdir``."""
    with task_session() as db:
        row = (
            db.execute(
                text("""
                SELECT n.id, n.code, n.is_demo, n.model_version_id, mv.sha256 AS model_sha256
                  FROM networks n
                  LEFT JOIN model_versions mv ON mv.id = n.model_version_id
                 WHERE n.id = :rid
            """),
                {"rid": int(network_id)},
            )
            .mappings()
            .first()
        )
        if row is None:
            raise ValueError(f"La red {network_id} no existe o no pertenece a la organización")

        code = str(row["code"])
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"), {"mun": code})
        src = active_path(code, db=db)
        if not src.is_file():
            raise ValueError(f"La red {network_id} no tiene un archivo .inp activo disponible")

        dst = Path(tmpdir) / "network_copy.inp"
        shutil.copy2(src, dst)
        sha = str(row["model_sha256"]) if row["model_sha256"] else documents.sha256_bytes(dst.read_bytes())
        meta = {
            "network_id": int(row["id"]),
            "code": code,
            "is_demo": bool(row["is_demo"]),
            "model_version_id": int(row["model_version_id"]) if row["model_version_id"] is not None else None,
            "model_sha256": sha,
        }
    return str(dst), meta


@celery_app.task(bind=True, name="api.tasks.tool_tasks.simulate_network")
def simulate_network(
    self: Any,
    network_id: int,
    hour: int = 12,
    duration_hours: int = 24,
    min_pressure_mwc: float | None = None,
) -> dict[str, Any]:
    """Runs EPANET/WNTR on a temporary copy of the active model and returns a compact summary."""
    from epanet.simulator import extract_results, run_simulation

    with tempfile.TemporaryDirectory(prefix="aq_tool_sim_") as tmpdir:
        inp_copy, meta = _copy_active_inp(network_id, tmpdir)
        threshold = min_pressure_mwc
        if threshold is None:
            with task_session() as db:
                thresholds = RegulatoryService(db).network_pressure_thresholds(network_id)
                threshold = thresholds["minima"]["valor"]

        sim = run_simulation(inp_copy, duration_hours=duration_hours)
        records = extract_results(sim["results"], sim["wn"], hour)

    junction_names = set(sim["wn"].junction_name_list)
    junction_records = [r for r in records if r["nodo_id"] in junction_names]
    if not junction_records:
        junction_records = records

    pressures = [float(r["presion"]) for r in junction_records]
    sorted_nodes = sorted(junction_records, key=lambda r: (float(r["presion"]), str(r["nodo_id"])))
    worst = [{"node_id": str(r["nodo_id"]), "pressure_mwc": round(float(r["presion"]), 3)} for r in sorted_nodes[:10]]
    below = (
        sum(1 for p in pressures if threshold is not None and p < float(threshold)) if threshold is not None else None
    )

    return {
        "tool_name": "simulate_network",
        "network_id": meta["network_id"],
        "hour": int(hour),
        "duration_hours": int(duration_hours),
        "total_nodes": len(junction_records),
        "min_pressure_mwc": round(min(pressures), 3) if pressures else None,
        "mean_pressure_mwc": round(sum(pressures) / len(pressures), 3) if pressures else None,
        "max_pressure_mwc": round(max(pressures), 3) if pressures else None,
        "min_pressure_threshold_mwc": float(threshold) if threshold is not None else None,
        "nodes_below_min": below,
        "worst_nodes": worst,
        "model_version_id": meta["model_version_id"],
        "model_sha256": meta["model_sha256"],
        "is_demo_network": meta["is_demo"],
    }


@celery_app.task(bind=True, name="api.tasks.tool_tasks.compute_confidence_band")
def compute_confidence_band(
    self: Any,
    network_id: int,
    target_hour: int | None = None,
    samples: int = confidence.MC_SAMPLES,
) -> dict[str, Any]:
    """Runs Monte Carlo confidence band on a temporary copy without persisting the band."""
    with tempfile.TemporaryDirectory(prefix="aq_tool_mc_") as tmpdir:
        inp_copy, meta = _copy_active_inp(network_id, tmpdir)
        with task_session() as db:
            rows = db.execute(
                text("SELECT node_id, level FROM node_confidence WHERE network_id = :rid"),
                {"rid": int(network_id)},
            ).all()
            levels = {str(r[0]): int(r[1]) for r in rows}

        mc = confidence.compute_montecarlo_band(
            inp_copy,
            levels=levels,
            samples=int(samples),
            target_hour=target_hour,
        )

    band: dict[str, tuple[float, float, float]] = mc["banda"]
    widths: list[dict[str, Any]] = [
        {
            "node_id": str(nid),
            "p05_mwc": round(float(v[0]), 3),
            "p95_mwc": round(float(v[1]), 3),
            "reference_mwc": round(float(v[2]), 3),
            "band_width_mwc": round(float(v[1]) - float(v[0]), 3),
        }
        for nid, v in band.items()
    ]
    widths.sort(key=lambda item: (-float(item["band_width_mwc"]), str(item["node_id"])))
    all_widths: list[float] = [float(item["band_width_mwc"]) for item in widths]
    assumptions = mc["supuestos"]

    return {
        "tool_name": "compute_confidence_band",
        "network_id": meta["network_id"],
        "reference_hour": int(mc["hora_referencia"]),
        "samples_requested": int(assumptions["muestras_pedidas"]),
        "samples_completed": int(assumptions["muestras"]),
        "samples_failed": int(assumptions["muestras_fallidas"]),
        "nodes_with_band": len(widths),
        "min_band_width_mwc": round(min(all_widths), 3) if all_widths else None,
        "mean_band_width_mwc": round(sum(all_widths) / len(all_widths), 3) if all_widths else None,
        "max_band_width_mwc": round(max(all_widths), 3) if all_widths else None,
        "highest_uncertainty_nodes": widths[:10],
        "model_version_id": meta["model_version_id"],
        "model_sha256": meta["model_sha256"],
        "is_demo_network": meta["is_demo"],
    }
