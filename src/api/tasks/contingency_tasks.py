# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0m: análisis de contingencia sobre una copia del modelo activo (cola ``simulacion_interactiva``)."""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from datetime import UTC, datetime
from typing import Any

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.contingency_tasks.analyze_contingency", bind=True)
def analyze_contingency(
    self: Any, network_id: int, element_type: str, element_ids: list[str], start_hour: int, duration_h: int
) -> dict[str, Any]:
    """El resultado vive en ``async_tasks.resultado`` y se consulta con GET /tareas/{task_id}."""
    from api.services import contingency as svc
    from api.services.auditoria.dictamen import sha256_archivo
    from api.services.confianza import resumen_niveles
    from api.services.modelos import ModelStore
    from api.services.normativo import ServicioNormativo
    from api.tasks.progreso import informar
    from api.tasks.scenarios import _obtener_ruta_inp_base

    temp_dir = None
    with sesion_de_tarea() as db:
        try:
            network = (
                db.execute(
                    text(
                        "SELECT id, code AS codigo, name AS nombre, population AS poblacion FROM networks WHERE id = :id"
                    ),
                    {"id": network_id},
                )
                .mappings()
                .first()
            )
            if not network:
                return {"estado": "error", "mensaje": f"La red {network_id} no existe"}
            informar(self, 10, "modelo", "Copiando el modelo activo de la red")
            source = _obtener_ruta_inp_base(network["codigo"])
            if not source or not os.path.exists(source):
                return {
                    "estado": "error",
                    "mensaje": f"No se encontró el modelo activo de la red '{network['codigo']}'",
                }
            # Mismo candado que escenarios y cierres: nunca se lee un modelo a medio promover
            db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :c))"), {"c": network["codigo"]})
            temp_dir = tempfile.mkdtemp(prefix=f"contingency_{network_id}_")
            copy = os.path.join(temp_dir, "modelo.inp")
            shutil.copyfile(source, copy)
            db.commit()

            rules = ServicioNormativo(db)
            minimum = rules.presion_minima(network["poblacion"])
            drop = rules.caida_critica()
            nodes = db.execute(
                text("SELECT id, sector, ST_X(geom), ST_Y(geom) FROM nodes WHERE network_id = :id"), {"id": network_id}
            ).all()
            version = ModelStore(db).activo(network["codigo"])
            sha256 = sha256_archivo(copy)
            confidence = resumen_niveles(db, network_id)
            db.commit()

            informar(self, 30, "simulacion", "Simulando la red con y sin la falla")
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
            position = {n[0]: (n[2], n[3]) for n in nodes}
            for row in result["nodes"]:
                row["lon"], row["lat"] = position.get(row["id"], (None, None))
            result.update(
                {
                    "estado": "completado",
                    "network": {"id": network["id"], "code": network["codigo"], "name": network["nombre"]},
                    "model": {
                        # Solo si la copia es de verdad esa versión (pudo promoverse otra entretanto)
                        "version": version.numero if version and version.sha256 == sha256 else None,
                        "sha256": sha256,
                        "simulated_at": datetime.now(UTC).isoformat(),
                    },
                    "confidence": {"total": confidence["total_nodos"], "levels": confidence["conteo"]},
                    "min_pressure_rule": minimum,
                }
            )
            logger.info(
                "[CONTINGENCY] network=%s type=%s elements=%d hours=%d seconds=%s",
                network["codigo"],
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
