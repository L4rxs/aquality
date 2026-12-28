# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0m: contingency analysis on a copy of the active model (queue ``simulation_interactive``)."""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from datetime import UTC, datetime
from typing import Any

from celery import shared_task
from sqlalchemy import text

from api.core.database import task_session

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.contingency_tasks.analyze_contingency", bind=True)
def analyze_contingency(
    self: Any, network_id: int, element_type: str, element_ids: list[str], start_hour: int, duration_h: int
) -> dict[str, Any]:
    """The result lives in ``async_tasks.result`` and is read with GET /tasks/{task_id}."""
    from api.services import contingency as svc
    from api.services.audit.opinion import file_sha256
    from api.services.confidence import levels_summary
    from api.services.model_versions import ModelStore
    from api.services.regulatory import RegulatoryService
    from api.tasks.progress import report
    from api.tasks.scenarios import _get_base_inp_path

    temp_dir = None
    with task_session() as db:
        try:
            network = (
                db.execute(
                    text("SELECT id, code, name, population, is_demo FROM networks WHERE id = :id"),
                    {"id": network_id},
                )
                .mappings()
                .first()
            )
            if not network:
                return {"estado": "error", "mensaje": f"La red {network_id} no existe"}
            report(self, 10, "modelo", "Copiando el modelo activo de la red")
            source = _get_base_inp_path(network["code"])
            if not source or not os.path.exists(source):
                return {
                    "estado": "error",
                    "mensaje": f"No se encontró el modelo activo de la red '{network['code']}'",
                }
            # Same lock as scenarios and shutdowns: a half-promoted model is never read
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :c))"), {"c": network["code"]})
            temp_dir = tempfile.mkdtemp(prefix=f"contingency_{network_id}_")
            copy = os.path.join(temp_dir, "modelo.inp")
            shutil.copyfile(source, copy)
            db.commit()

            rules = RegulatoryService(db)
            minimum = rules.min_pressure(network["population"])
            drop = rules.critical_drop()
            nodes = db.execute(
                text("SELECT id, sector, ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :id"), {"id": network_id}
            ).all()
            version = ModelStore(db).active_version(network["code"])
            sha256 = file_sha256(copy)
            confidence = levels_summary(db, network_id)
            db.commit()

            report(self, 30, "simulacion", "Simulando la red con y sin la falla")
            try:
                result = svc.analyze_contingency(
                    copy,
                    element_type,
                    element_ids,
                    start_hour,
                    duration_h,
                    temp_dir,
                    min_pressure=minimum["valor"],
                    drop_threshold=drop["valor"],
                    sector_of={n[0]: n[1] for n in nodes if n[1]},
                )
            except ValueError as exc:
                return {"estado": "error", "mensaje": str(exc)}
            if network["is_demo"]:
                result["notice"] = svc.public_notice(result, is_demo=True)
            position = {n[0]: (n[2], n[3]) for n in nodes}
            for row in result["nodes"]:
                row["lon"], row["lat"] = position.get(row["id"], (None, None))
            result.update(
                {
                    "estado": "completado",
                    "network": {"id": network["id"], "code": network["code"], "name": network["name"]},
                    "model": {
                        # Only if the copy really is that version (another one may have been promoted meanwhile)
                        "version": version.number if version and version.sha256 == sha256 else None,
                        "sha256": sha256,
                        "simulated_at": datetime.now(UTC).isoformat(),
                    },
                    "confidence": {"total": confidence["total_nodos"], "levels": confidence["conteo"]},
                    "min_pressure_rule": minimum,
                }
            )
            logger.info(
                "[CONTINGENCY] network=%s type=%s elements=%d hours=%d seconds=%s",
                network["code"],
                element_type,
                len(element_ids),
                duration_h,
                result["simulation"]["seconds"],
            )
            return result
        except Exception as exc:
            db.rollback()
            logger.error("[CONTINGENCY] network=%s: %s", network_id, exc, exc_info=True)
            return {"estado": "error", "mensaje": f"No se pudo simular la contingencia: {exc}"}
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
