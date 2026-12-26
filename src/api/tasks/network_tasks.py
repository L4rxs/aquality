# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Tasks of "Add network" (F25; F27 step 0A).

- ``analyze_import``: preliminary report of an uploaded ``.inp`` (reading, coordinates, diagnosis
  and trial simulation). It runs in the interactive queue because the screen waits for its result;
  with a 5,000-node network it can take more than 30 s, longer than the HTTP client's timeout.
- ``run_network_upload_pipeline``: load of a confirmed network (import, framing, initial simulation
  and confidence levels). The network is created inactive when confirmed and this task **activates**
  it only if everything went well; if it fails, it stays inactive and the task ends as FAILED with
  the reason (the screen shows it).

Each stage of the load goes to the log with its duration and to the task's progress. The Monte Carlo
confidence band (≈ 30 complete simulations, most of the time in a large network: it was the ~170 s
gap without logs that the user saw) no longer delays the activation: it is enqueued apart in
``simulation_batch`` when the network is already ready.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from celery import shared_task
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.database import task_session
from epanet.importer import import_network
from epanet.simulator import simulate_network

logger = logging.getLogger(__name__)

BAND_TASK = "api.tasks.confidence_tasks.recompute_confidence_task"
# F27b (D-F11-2): the confidence band (about 420 MB and 3 min with 5,000 nodes, measured on the user's PC) coincided
# with the first drawing of the new network (tiles and API). It is enqueued with a delay; it runs in simulation_batch,
# which has a single process with a memory limit and is recycled.
BAND_DELAY_S = int(os.getenv("CONFIANZA_RETRASO_TRAS_IMPORTAR_S", "300"))


@shared_task(name="api.tasks.network_tasks.analyze_import", bind=True)
def analyze_import(self: Any, import_id: str) -> dict[str, Any]:
    """Preliminary report of an import with status ``analizando`` (see `network_registration.analyze_import`)."""
    from api.services import network_registration

    def progress(stage: str, percentage: int, message: str) -> None:
        # Short transaction of its own: the screen reads the progress while the analysis goes on.
        with task_session() as short:
            network_registration.save_progress(short, import_id, stage, percentage, message)

    with task_session() as db:
        return network_registration.analyze_import(db, import_id, progress)


def _fit_view(db: Session, network_id: int) -> None:
    """``bounding_box`` of the network from its nodes (the map needs it to frame the network)."""
    bbox = db.execute(
        text("""
        SELECT ST_XMin(ST_Extent(geom)), ST_YMin(ST_Extent(geom)),
               ST_XMax(ST_Extent(geom)), ST_YMax(ST_Extent(geom))
        FROM nodes WHERE network_id = :mid AND is_active = true
    """),
        {"mid": network_id},
    ).fetchone()
    if bbox and bbox[0] is not None:
        db.execute(
            text("""
            UPDATE networks SET bounding_box = ST_MakeEnvelope(:x1, :y1, :x2, :y2, 4326) WHERE id = :mid
        """),
            {
                "x1": float(bbox[0]),
                "y1": float(bbox[1]),
                "x2": float(bbox[2]),
                "y2": float(bbox[3]),
                "mid": network_id,
            },
        )


@shared_task(name="api.tasks.network_tasks.run_network_upload_pipeline", bind=True)
def run_network_upload_pipeline(
    self: Any,
    inp_path: str | None,
    network_id: int,
    network_code: str,
    enable_ai: bool,
    user_id: int,
) -> dict[str, Any]:
    """Imports, frames, simulates, computes confidence levels and activates the network; then enqueues the band.

    F11: the model comes from the model repository (the network's active version), not from a path on the
    server that confirmed the import; ``inp_path`` stays for tasks enqueued before F11.
    """
    task_id = self.request.id
    start = time.perf_counter()
    timings: dict[str, float] = {}
    logger.info("Carga de la red %s (id %s), tarea %s: inicio", network_code, network_id, task_id)

    with task_session() as db:

        def stage(name: str, message: str, progress: int) -> None:
            """Log with the accumulated time, Celery progress and message in async_tasks."""
            logger.info(
                "Carga de la red %s: %s (%s %%, %.1f s)",
                network_code,
                message,
                progress,
                time.perf_counter() - start,
            )
            self.update_state(state="IN_PROGRESS", meta={"progress": progress, "mensaje": message, "etapa": name})
            db.execute(
                text("UPDATE async_tasks SET status = 'IN_PROGRESS', result = CAST(:r AS JSONB) WHERE id = :t"),
                {"r": json.dumps({"mensaje": message, "etapa": name, "progreso": progress}), "t": task_id},
            )
            db.commit()

        def measure(name: str, t0: float) -> None:
            timings[name] = round(time.perf_counter() - t0, 2)

        try:
            stage("importacion", "Importando nodos y tuberías", 10)
            t0 = time.perf_counter()
            from api.tasks.active_model import active_path

            path = str(active_path(network_code, db)) if not inp_path or not os.path.exists(inp_path) else inp_path
            import_result = import_network(path, network_code, recreate=True, db=db)
            db.commit()
            measure("importacion_s", t0)

            stage("encuadre", "Encuadrando la red en el mapa", 30)
            t0 = time.perf_counter()
            _fit_view(db, network_id)
            db.commit()
            measure("encuadre_s", t0)

            stage("simulacion", "Ejecutando la simulación inicial de 24 h", 40)
            t0 = time.perf_counter()
            # simulate_network raises SimulationError if it fails; the except records FAILED.
            sim_result = simulate_network(network_code, db=db)
            db.commit()
            measure("simulacion_s", t0)

            stage("confianza", "Calculando los niveles de confianza N0–N3", 85)
            t0 = time.perf_counter()
            from api.services.confidence import recompute_confidence

            confidence = recompute_confidence(db, network_id, with_band=False)
            measure("confianza_s", t0)

            # Only now is the network active (F25: nothing is activated before loading and simulating well)
            db.execute(text("UPDATE networks SET is_active = TRUE WHERE id = :mid"), {"mid": network_id})
            db.commit()
            timings["total_s"] = round(time.perf_counter() - start, 2)

            final_result = {
                "success": True,
                "mensaje": "Red lista y simulada",
                "import_stats": import_result,
                "sim_stats": sim_result,
                "confianza": confidence["conteo"],
                "tiempos": timings,
                "banda_confianza": f"en cola: empieza en {BAND_DELAY_S} s (F27b)",
            }
            self.update_state(state="SUCCESS", meta=final_result)
            db.execute(
                text("UPDATE async_tasks SET status = 'COMPLETED', result = CAST(:r AS JSONB) WHERE id = :t"),
                {"r": json.dumps(final_result, default=str), "t": task_id},
            )
            db.commit()
            logger.info("Carga de la red %s terminada: %s", network_code, timings)
        except Exception as e:
            logger.error("Carga de la red %s fallida: %s", network_code, e, exc_info=True)
            # Roll back the failed transaction before recording the error, and do NOT use a manual
            # update_state(state='FAILURE'): it corrupts the backend's meta (exc_type is missing) and breaks GET
            # /tareas/{id}. The final `raise` lets Celery record the FAILURE correctly.
            db.rollback()
            db.execute(
                text("UPDATE async_tasks SET status = 'FAILED', error = :msg WHERE id = :t"),
                {"msg": str(e)[:2000], "t": task_id},
            )
            db.commit()
            raise

    # The uncertainty band (Monte Carlo) does not block the activation: it goes in the batch queue.
    try:
        from core.celery_app import celery_app

        celery_app.send_task(BAND_TASK, kwargs={"network_id": network_id, "with_band": True}, countdown=BAND_DELAY_S)
        logger.info(
            "Carga de la red %s: banda de confianza encolada en simulation_batch (empieza en %d s)",
            network_code,
            BAND_DELAY_S,
        )
    except Exception:
        logger.warning("No se pudo encolar la banda de confianza de %s", network_code, exc_info=True)
    return final_result
