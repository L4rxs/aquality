# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Carga de una red confirmada (F25): importación del .inp, encuadre, simulación inicial y confianza.

La red se crea inactiva al confirmar la importación y esta tarea la **activa**
solo si todo terminó bien; si falla, queda inactiva y la tarea en FAILED con el
motivo (la pantalla lo muestra).
"""

import json
import logging
from typing import Any

from celery import shared_task
from sqlalchemy import text

from api.core.database import sesion_de_tarea
from epanet.importer import importar
from epanet.simulator import simulate_municipio

logger = logging.getLogger(__name__)


@shared_task(name="api.tasks.redes_tasks.run_red_upload_pipeline", bind=True)
def run_red_upload_pipeline(
    self: Any,
    inp_path: str,
    municipio_id: int,
    municipio_codigo: str,
    activar_ia: bool,
    usuario_id: int,
) -> dict[str, Any]:
    """
    Pipeline de subida de red INP: importación y simulación.
    """
    task_id = self.request.id
    logger.info(f"Iniciando pipeline de subida de red para {municipio_codigo} (task_id: {task_id})")

    with sesion_de_tarea() as db:
        try:

            def update_db_state(estado: str, mensaje: str, progreso: int) -> None:
                self.update_state(state=estado, meta={"progress": progreso, "mensaje": mensaje})
                db.execute(
                    text("""
                    UPDATE tareas_async
                    SET estado = :estado, resultado = CAST(:mensaje AS JSONB)
                    WHERE id = :task_id
                """),
                    {"estado": estado, "mensaje": json.dumps({"mensaje": mensaje}), "task_id": task_id},
                )
                db.commit()

            # 1. Actualizar estado -> 'importando'
            update_db_state("IN_PROGRESS", "Importando nodos y tuberías", 20)

            # 2. Llamar importar(inp_path, codigo_red, recreate=True)
            logger.info("Importando red...")
            # Misma sesión: los nodos se confirman antes de simular.
            import_result = importar(inp_path, municipio_codigo, recreate=True, db=db)
            db.commit()

            # 3. Actualizar estado -> 'simulando'
            update_db_state("IN_PROGRESS", "Ejecutando simulación inicial", 60)

            # 3b. Calcular bounding_box del municipio desde los nodos importados
            # (los uploads dejan bounding_box NULL; el mapa lo necesita para encuadrar).
            bbox = db.execute(
                text("""
                SELECT ST_XMin(ST_Extent(geom)), ST_YMin(ST_Extent(geom)),
                       ST_XMax(ST_Extent(geom)), ST_YMax(ST_Extent(geom))
                FROM nodos WHERE municipio_id = :mid AND activo = true
            """),
                {"mid": municipio_id},
            ).fetchone()
            if bbox and bbox[0] is not None:
                db.execute(
                    text("""
                    UPDATE municipios
                    SET bounding_box = ST_MakeEnvelope(:x1, :y1, :x2, :y2, 4326)
                    WHERE id = :mid
                """),
                    {
                        "x1": float(bbox[0]),
                        "y1": float(bbox[1]),
                        "x2": float(bbox[2]),
                        "y2": float(bbox[3]),
                        "mid": municipio_id,
                    },
                )
                db.commit()
                logger.info(f"bounding_box actualizado para municipio {municipio_id}")

            # 4. Llamar simulate_municipio(codigo_red)
            logger.info("Simulando red...")
            # simulate_municipio lanza SimulationError si falla (ya no devuelve
            # success=False); el except de abajo registra FAILED en tareas_async.
            sim_result = simulate_municipio(municipio_codigo, db=db)
            db.commit()

            # Semana 2: niveles de confianza N0–N3 y banda de la red recién cargada
            from api.services.confianza import recalcular_confianza
            from epanet.simulator import get_default_inp_path

            recalcular_confianza(db, municipio_id, str(get_default_inp_path(municipio_codigo)))

            # 5. Solo ahora la red queda activa (F25: nada se activa antes de cargar y simular bien)
            db.execute(text("UPDATE municipios SET activo = TRUE WHERE id = :mid"), {"mid": municipio_id})
            db.commit()

            # 6. Actualizar estado -> 'listo'
            final_result = {
                "success": True,
                "mensaje": "Red lista y simulada",
                "import_stats": import_result,
                "sim_stats": sim_result,
            }

            self.update_state(state="SUCCESS", meta=final_result)
            db.execute(
                text("""
                UPDATE tareas_async
                SET estado = 'COMPLETED', resultado = CAST(:resultado AS JSONB)
                WHERE id = :task_id
            """),
                {"resultado": json.dumps(final_result), "task_id": task_id},
            )
            db.commit()

            return final_result

        except Exception as e:
            logger.error(f"Error en pipeline de subida de red: {e}")
            # Rollback de la transacción fallida antes de registrar el error,
            # y NO usar update_state(state='FAILURE') manual: corrompe el meta
            # del backend (falta exc_type) y rompe GET /tareas/{id}.
            # El `raise` final deja que Celery registre el FAILURE correctamente.
            db.rollback()
            db.execute(
                text("""
                UPDATE tareas_async
                SET estado = 'FAILED', error = :msg
                WHERE id = :task_id
            """),
                {"msg": str(e)[:2000], "task_id": task_id},
            )
            db.commit()
            raise
