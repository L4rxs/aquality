import logging
import os
import json
from typing import Dict
from celery import shared_task
from sqlalchemy import text

from api.core.database import SessionLocal
from src.epanet.importer import importar
from src.epanet.simulator import simulate_municipio

logger = logging.getLogger(__name__)

@shared_task(name="api.tasks.redes_tasks.run_red_upload_pipeline", bind=True, queue="simulacion")
def run_red_upload_pipeline(
    self,
    inp_path: str,
    municipio_id: int,
    municipio_codigo: str,
    activar_ia: bool,
    usuario_id: int,
) -> Dict:
    """
    Pipeline de subida de red INP: importación y simulación.
    """
    task_id = self.request.id
    logger.info(f"Iniciando pipeline de subida de red para {municipio_codigo} (task_id: {task_id})")
    
    with SessionLocal() as db:
        try:
            def update_db_state(estado: str, mensaje: str, progreso: int):
                self.update_state(state=estado, meta={'progress': progreso, 'mensaje': mensaje})
                db.execute(text("""
                    UPDATE tareas_async
                    SET estado = :estado, resultado = :mensaje::jsonb
                    WHERE id = :task_id
                """), {
                    "estado": estado, 
                    "mensaje": json.dumps({"mensaje": mensaje}), 
                    "task_id": task_id
                })
                db.commit()

            # 1. Actualizar estado -> 'importando'
            update_db_state('IN_PROGRESS', 'Importando nodos y tuberías', 20)

            # 2. Llamar importar(inp_path, codigo_red, recreate=True)
            logger.info("Importando red...")
            import_result = importar(inp_path, municipio_codigo, recreate=True)
            if not import_result.get("success", False):
                raise Exception(f"Error importando red: {import_result.get('error', 'Error desconocido')}")

            # 3. Actualizar estado -> 'simulando'
            update_db_state('IN_PROGRESS', 'Ejecutando simulación inicial', 60)

            # 4. Llamar simulate_municipio(codigo_red)
            logger.info("Simulando red...")
            sim_result = simulate_municipio(municipio_codigo)
            if not sim_result.get("success", False):
                raise Exception(f"Error simulando red: {sim_result.get('error', 'Error desconocido')}")

            # 5. Si activar_ia, encolar preparación IA
            if activar_ia:
                update_db_state('IN_PROGRESS', 'Preparando IA con histórico simulado', 80)
                logger.info("Preparación IA no implementada por completo en esta fase, omitiendo...")

            # 6. Actualizar estado -> 'listo'
            final_result = {
                "success": True,
                "mensaje": "Red lista y simulada",
                "import_stats": import_result,
                "sim_stats": sim_result
            }
            
            self.update_state(state='SUCCESS', meta=final_result)
            db.execute(text("""
                UPDATE tareas_async
                SET estado = 'COMPLETED', resultado = :resultado::jsonb
                WHERE id = :task_id
            """), {"resultado": json.dumps(final_result), "task_id": task_id})
            db.commit()

            return final_result

        except Exception as e:
            logger.error(f"Error en pipeline de subida de red: {e}")
            self.update_state(state='FAILURE', meta={'error': str(e)})
            db.execute(text("""
                UPDATE tareas_async
                SET estado = 'FAILED', error = :msg
                WHERE id = :task_id
            """), {"msg": str(e), "task_id": task_id})
            db.commit()
            raise e
