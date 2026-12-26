# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F12: simulation of the visit plan at the planned time (queue
`simulation_interactive` through `task_routes`, limit in `LIMITS`).

Copies the active model under the same lock as scenarios and shutdowns (it never reads a half-promoted
red_activa.inp nor writes to it), simulates the hour of the pattern that matches the visit's local time
and computes the Monte Carlo p05–p95 band at that same hour. The result goes to visit_plan_points; if it
fails, the plan says "Sin simulación para esa hora".
"""

import logging
import os
import shutil
import tempfile

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.visit_tasks.simulate_visit_plan")
def simulate_visit_plan(plan_id: int) -> dict:
    from api.services import visits as svc
    from api.services.audit.opinion import file_sha256
    from api.tasks.scenarios import _get_base_inp_path

    with task_session() as db:
        temp_dir = None
        try:
            p = (
                db.execute(
                    text("""
                SELECT p.id, p.status AS estado,
                       m.code AS codigo FROM visit_plans p JOIN networks m ON m.id = p.network_id
                 WHERE p.id = :p
            """),
                    {"p": plan_id},
                )
                .mappings()
                .first()
            )
            if not p:
                return {"estado": "error", "mensaje": f"El plan {plan_id} no existe"}
            db.execute(text("UPDATE visit_plans SET simulation_status = 'ejecutando' WHERE id = :p"), {"p": plan_id})
            db.commit()
            inp = _get_base_inp_path(p["codigo"])
            if not inp or not os.path.exists(inp):
                raise FileNotFoundError(f"No se encontró el modelo activo de la red '{p['codigo']}'")
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :c))"), {"c": p["codigo"]})
            temp_dir = tempfile.mkdtemp(prefix=f"visita_{plan_id}_")
            copied = os.path.join(temp_dir, "modelo.inp")
            shutil.copyfile(inp, copied)
            db.commit()
            result = svc.simulate(db, plan_id, copied, file_sha256(copied))
            logger.info("[VISITA] plan=%s hora=%s puntos=%s", plan_id, result["hora"], result["puntos"])
            return {"estado": "completado", **result}
        except Exception as exc:
            db.rollback()
            logger.error("[VISITA] plan=%s: %s", plan_id, exc, exc_info=True)
            db.execute(
                text("""
                UPDATE visit_plans SET simulation_status = 'error', simulation_error = :e WHERE id = :p
            """),
                {"e": f"No se pudo simular el modelo a esa hora ({exc})"[:500], "p": plan_id},
            )
            db.commit()
            return {"estado": "error", "mensaje": f"No se pudo simular el plan: {exc}"}
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
