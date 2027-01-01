# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Cleanup of hung tasks (F3, beat every 5 min, default queue).

If a worker dies halfway through a task, its record stays as pending or running. Here whatever has
gone more than twice its time limit without finishing is marked ``error``, with a message that says
so. If Celery redelivers the message later, ``TrackedTask`` retries it and the record moves on
again; if the redeliveries run out, it ends as an explicit error.
"""

import logging
from collections.abc import Iterable
from datetime import datetime

from celery import shared_task
from sqlalchemy import text

from api.core.database import engine, task_session
from core.celery_app import task_limit
from core.tracked_task import mark_domain_error

logger = logging.getLogger(__name__)

AUDIT_TASK = "api.tasks.audit_tasks.run_audit_task"
CALIBRATION_TASK = "api.tasks.calibration.run_calibration_pipeline"
SCENARIO_TASK = "api.tasks.scenarios.run_scenario_simulation"
ORDER_SIMULATION_TASK = "api.tasks.scada_tasks.simulate_before_operating"


def _message(seconds: int) -> str:
    return (
        f"Sin respuesta del worker durante más de {seconds} s (2× el límite de la tarea): "
        f"se marcó como error. Si el worker se reinicia, la tarea se reintenta."
    )


def clean(now: datetime | None = None, scope: dict[str, Iterable] | None = None) -> dict[str, int]:
    """
    Marks expired records as error. ``now`` sets the clock in tests; by default it is the
    database's time.

    ``scope`` (tests only) limits the cleanup to the given records:
    ``{"async_tasks": [task_id…], "audit_runs": [id…], "calibrations": [id…],
    "scada_commands": [id…]}``.
    A missing key is the same as an empty list. That way a test with the clock moved forward does not
    mark as error the open rows of others in the database where it runs. The *beat* calls it without
    ``scope``: it cleans everything.
    """
    everything = scope is None
    scope = scope or {}
    params = {
        "ahora": now,
        "todo": everything,
        "ids_tareas": [str(i) for i in scope.get("tareas_async", [])],
        "ids_runs": [int(i) for i in scope.get("auditoria_corridas", [])],
        "ids_cal": [int(i) for i in scope.get("calibraciones", [])],
        "ids_cmd": [int(i) for i in scope.get("comandos_scada", [])],
    }
    clock = "COALESCE(CAST(:ahora AS timestamptz), NOW())"
    audit_limit = task_limit(AUDIT_TASK)
    calibration_limit = task_limit(CALIBRATION_TASK)
    default_limit = task_limit("")
    order_limit = task_limit(ORDER_SIMULATION_TASK)
    count_value = {"tareas_async": 0, "auditoria_corridas": 0, "calibraciones": 0, "escenarios": 0, "comandos_scada": 0}

    with engine.begin() as conn:
        # 1. async_tasks: each row with its own limit (stored when enqueued)
        expired = (
            conn.execute(
                text(f"""
            UPDATE async_tasks
               SET status = 'FAILED',
                   error = 'Sin respuesta del worker durante más de ' || (2 * COALESCE(time_limit_s, :lim_def))
                           || ' s (2× el límite de la tarea): se marcó como error. '
                           || 'Si el worker se reinicia, la tarea se reintenta.',
                   updated_at = NOW()
             WHERE status IN ('PENDIENTE', 'PENDING', 'IN_PROGRESS')
               AND (:todo OR id = ANY(CAST(:ids_tareas AS text[])))
               AND COALESCE(started_at, created_at)
                   < {clock} - make_interval(secs => 2 * COALESCE(time_limit_s, :lim_def))
         RETURNING id, task_type, reference_id, error
        """),
                {**params, "lim_def": default_limit},
            )
            .mappings()
            .all()
        )
        count_value["tareas_async"] = len(expired)
        for v in expired:
            mark_domain_error(conn, v["id"], v["error"])
            if v["task_type"] == "escenario":
                count_value["escenarios"] += conn.execute(
                    text("""
                    UPDATE scenarios SET status = 'error', result_notes = :e
                     WHERE id = :id AND status = 'simulando'
                """),
                    {"id": v["reference_id"], "e": v["error"]},
                ).rowcount

        # 2. audit_runs without a row in async_tasks (from before F3) or already expired
        projects = (
            conn.execute(
                text(f"""
            UPDATE audit_runs
               SET status = 'error', error = :e, completed_at = NOW()
             WHERE status IN ('pendiente', 'ejecutando')
               AND (:todo OR id = ANY(CAST(:ids_runs AS int[])))
               AND started_at < {clock} - make_interval(secs => :s)
         RETURNING project_id
        """),
                {**params, "s": 2 * audit_limit, "e": _message(2 * audit_limit)},
            )
            .scalars()
            .all()
        )
        count_value["auditoria_corridas"] = len(projects)
        if projects:
            conn.execute(
                text("""
                UPDATE audit_projects p SET status = 'error'
                 WHERE p.id = ANY(:ids) AND p.status = 'auditando'
                   AND NOT EXISTS (SELECT 1 FROM audit_runs r
                                    WHERE r.project_id = p.id AND r.status IN ('pendiente', 'ejecutando'))
            """),
                {"ids": list(projects)},
            )

        # 3. expired running calibrations. One whose task is still open follows the limit of its own task (step 1): a
        #    roughness calibration (E1c) may take twice as long as a demand one, and wait in the queue
        count_value["calibraciones"] += conn.execute(
            text(f"""
            UPDATE calibrations SET status = 'error', completed_at = NOW()
             WHERE status = 'ejecutando'
               AND (:todo OR id = ANY(CAST(:ids_cal AS int[])))
               AND created_at < {clock} - make_interval(secs => :s)
               AND NOT EXISTS (SELECT 1 FROM async_tasks a WHERE a.id = calibrations.task_id
                                  AND a.status IN ('PENDIENTE', 'PENDING', 'IN_PROGRESS'))
        """),
            {**params, "s": 2 * calibration_limit},
        ).rowcount

        # 4. F24c (D-M2-10): remote control orders without a pre-simulation (the worker did not take it or died). They
        #    used to stay as "SIMULANDO" forever; they are rejected with the reason and can be requested again. They
        #    are never executed without a simulation.
        count_value["comandos_scada"] = conn.execute(
            text(f"""
            UPDATE scada_commands
               SET status = 'rechazado', rejection_reason = :e
             WHERE status = 'pendiente_simulacion'
               AND (:todo OR id = ANY(CAST(:ids_cmd AS int[])))
               AND created_at < {clock} - make_interval(secs => :s)
        """),
            {
                **params,
                "s": 2 * order_limit,
                "e": f"Venció: sin simulación previa en {2 * order_limit} s. No se ejecutó; vuelva a solicitarla.",
            },
        ).rowcount

    if any(count_value.values()):
        logger.warning("[LIMPIEZA] Registros colgados marcados como error: %s", count_value)
    return count_value


@shared_task(name="api.tasks.maintenance_tasks.clean_stuck_tasks")
def clean_stuck_tasks() -> dict[str, int]:
    return clean()


@shared_task(name="api.tasks.maintenance_tasks.purge_assistant")
def purge_assistant() -> dict[str, int]:
    """E3a: deletes the assistant sessions whose retention ended and expires the approvals nobody decided."""
    from api.services.assistant import sessions

    with task_session() as db:
        result = sessions.purge(db)
    if any(result.values()):
        logger.info("[ASISTENTE] Borrado por vencimiento: %s", result)
    return result
