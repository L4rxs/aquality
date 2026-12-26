# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F12: simulación del plan de visita a la hora prevista (cola
`simulacion_interactiva` por `task_routes`, límite en `LIMITES`).

Copia el modelo activo bajo el mismo candado que escenarios y cierres (nunca
lee un red_activa.inp a medio promover ni escribe en él), simula la hora del
patrón correspondiente a la hora local de la visita y calcula la banda
p05–p95 Monte Carlo a esa misma hora. El resultado queda en
visit_plan_points; si falla, el plan dice "Sin simulación para esa hora".
"""

import logging
import os
import shutil
import tempfile

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.visitas_tasks.simular_plan_visita")
def simular_plan_visita(plan_id: int) -> dict:
    from api.services import visitas as svc
    from api.services.auditoria.dictamen import sha256_archivo
    from api.tasks.scenarios import _obtener_ruta_inp_base

    with sesion_de_tarea() as db:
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
            inp = _obtener_ruta_inp_base(p["codigo"])
            if not inp or not os.path.exists(inp):
                raise FileNotFoundError(f"No se encontró el modelo activo de la red '{p['codigo']}'")
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :c))"), {"c": p["codigo"]})
            temp_dir = tempfile.mkdtemp(prefix=f"visita_{plan_id}_")
            copia = os.path.join(temp_dir, "modelo.inp")
            shutil.copyfile(inp, copia)
            db.commit()
            resultado = svc.simular(db, plan_id, copia, sha256_archivo(copia))
            logger.info("[VISITA] plan=%s hora=%s puntos=%s", plan_id, resultado["hora"], resultado["puntos"])
            return {"estado": "completado", **resultado}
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
