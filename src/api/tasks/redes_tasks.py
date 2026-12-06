# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Tareas de "Añadir red" (F25; paso 0A de F27).

- ``analizar_importacion``: informe previo de un ``.inp`` subido (lectura,
  coordenadas, diagnóstico y simulación de prueba). Corre en la cola
  interactiva porque la pantalla espera su resultado; con una red de 5.000
  nodos puede pasar de 30 s, más que el plazo del cliente HTTP.
- ``run_red_upload_pipeline``: carga de una red confirmada (importación,
  encuadre, simulación inicial y niveles de confianza). La red se crea inactiva
  al confirmar y esta tarea la **activa** solo si todo terminó bien; si falla,
  queda inactiva y la tarea en FAILED con el motivo (la pantalla lo muestra).

Cada etapa de la carga queda en el log con su duración y en el progreso de la
tarea. La banda Monte Carlo de confianza (≈ 30 simulaciones completas, la mayor
parte del tiempo en una red grande: era el hueco de ~170 s sin logs que vio el
usuario) ya no retrasa la activación: se encola aparte en ``simulacion_batch``
cuando la red ya está lista.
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

from api.core.database import sesion_de_tarea
from epanet.importer import importar
from epanet.simulator import simulate_municipio

logger = logging.getLogger(__name__)

TAREA_BANDA = "api.tasks.confianza_tasks.recalcular_confianza_task"
# F27b (D-F11-2): la banda de confianza (unos 420 MB y 3 min con 5.000 nodos, medido en el PC del
# usuario) coincidía con el primer dibujo de la red nueva (teselas y API). Se encola con retraso;
# corre en simulacion_batch, que tiene un solo proceso con límite de memoria y se recicla.
RETRASO_BANDA_S = int(os.getenv("CONFIANZA_RETRASO_TRAS_IMPORTAR_S", "300"))


@shared_task(name="api.tasks.redes_tasks.analizar_importacion", bind=True)
def analizar_importacion(self: Any, importacion_id: str) -> dict[str, Any]:
    """Informe previo de una importación en estado ``analizando`` (ver `redes_alta.analizar_importacion`)."""
    from api.services import redes_alta

    def progreso(etapa: str, porcentaje: int, mensaje: str) -> None:
        # Transacción corta y propia: la pantalla lee el progreso mientras el análisis sigue.
        with sesion_de_tarea() as corta:
            redes_alta.guardar_progreso(corta, importacion_id, etapa, porcentaje, mensaje)

    with sesion_de_tarea() as db:
        return redes_alta.analizar_importacion(db, importacion_id, progreso)


def _encuadre(db: Session, municipio_id: int) -> None:
    """``bounding_box`` de la red desde sus nodos (el mapa lo necesita para encuadrar)."""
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
            UPDATE municipios SET bounding_box = ST_MakeEnvelope(:x1, :y1, :x2, :y2, 4326) WHERE id = :mid
        """),
            {
                "x1": float(bbox[0]),
                "y1": float(bbox[1]),
                "x2": float(bbox[2]),
                "y2": float(bbox[3]),
                "mid": municipio_id,
            },
        )


@shared_task(name="api.tasks.redes_tasks.run_red_upload_pipeline", bind=True)
def run_red_upload_pipeline(
    self: Any,
    inp_path: str | None,
    municipio_id: int,
    municipio_codigo: str,
    activar_ia: bool,
    usuario_id: int,
) -> dict[str, Any]:
    """Importa, encuadra, simula, calcula niveles de confianza y activa la red; luego encola la banda.

    F11: el modelo sale del repositorio de modelos (versión activa de la red), no de
    una ruta del servidor que confirmó la importación; ``inp_path`` queda por
    compatibilidad con tareas encoladas antes de F11.
    """
    task_id = self.request.id
    inicio = time.perf_counter()
    tiempos: dict[str, float] = {}
    logger.info("Carga de la red %s (id %s), tarea %s: inicio", municipio_codigo, municipio_id, task_id)

    with sesion_de_tarea() as db:

        def etapa(nombre: str, mensaje: str, progreso: int) -> None:
            """Log con el tiempo acumulado, progreso de Celery y mensaje en tareas_async."""
            logger.info(
                "Carga de la red %s: %s (%s %%, %.1f s)",
                municipio_codigo,
                mensaje,
                progreso,
                time.perf_counter() - inicio,
            )
            self.update_state(state="IN_PROGRESS", meta={"progress": progreso, "mensaje": mensaje, "etapa": nombre})
            db.execute(
                text("UPDATE tareas_async SET estado = 'IN_PROGRESS', resultado = CAST(:r AS JSONB) WHERE id = :t"),
                {"r": json.dumps({"mensaje": mensaje, "etapa": nombre, "progreso": progreso}), "t": task_id},
            )
            db.commit()

        def medir(nombre: str, t0: float) -> None:
            tiempos[nombre] = round(time.perf_counter() - t0, 2)

        try:
            etapa("importacion", "Importando nodos y tuberías", 10)
            t0 = time.perf_counter()
            from api.tasks.modelo_activo import ruta_activa

            ruta = str(ruta_activa(municipio_codigo, db)) if not inp_path or not os.path.exists(inp_path) else inp_path
            import_result = importar(ruta, municipio_codigo, recreate=True, db=db)
            db.commit()
            medir("importacion_s", t0)

            etapa("encuadre", "Encuadrando la red en el mapa", 30)
            t0 = time.perf_counter()
            _encuadre(db, municipio_id)
            db.commit()
            medir("encuadre_s", t0)

            etapa("simulacion", "Ejecutando la simulación inicial de 24 h", 40)
            t0 = time.perf_counter()
            # simulate_municipio lanza SimulationError si falla; el except registra FAILED.
            sim_result = simulate_municipio(municipio_codigo, db=db)
            db.commit()
            medir("simulacion_s", t0)

            etapa("confianza", "Calculando los niveles de confianza N0–N3", 85)
            t0 = time.perf_counter()
            from api.services.confianza import recalcular_confianza

            confianza = recalcular_confianza(db, municipio_id, con_banda=False)
            medir("confianza_s", t0)

            # Solo ahora la red queda activa (F25: nada se activa antes de cargar y simular bien)
            db.execute(text("UPDATE municipios SET activo = TRUE WHERE id = :mid"), {"mid": municipio_id})
            db.commit()
            tiempos["total_s"] = round(time.perf_counter() - inicio, 2)

            final_result = {
                "success": True,
                "mensaje": "Red lista y simulada",
                "import_stats": import_result,
                "sim_stats": sim_result,
                "confianza": confianza["conteo"],
                "tiempos": tiempos,
                "banda_confianza": f"en cola: empieza en {RETRASO_BANDA_S} s (F27b)",
            }
            self.update_state(state="SUCCESS", meta=final_result)
            db.execute(
                text("UPDATE tareas_async SET estado = 'COMPLETED', resultado = CAST(:r AS JSONB) WHERE id = :t"),
                {"r": json.dumps(final_result, default=str), "t": task_id},
            )
            db.commit()
            logger.info("Carga de la red %s terminada: %s", municipio_codigo, tiempos)
        except Exception as e:
            logger.error("Carga de la red %s fallida: %s", municipio_codigo, e, exc_info=True)
            # Rollback de la transacción fallida antes de registrar el error,
            # y NO usar update_state(state='FAILURE') manual: corrompe el meta
            # del backend (falta exc_type) y rompe GET /tareas/{id}.
            # El `raise` final deja que Celery registre el FAILURE correctamente.
            db.rollback()
            db.execute(
                text("UPDATE tareas_async SET estado = 'FAILED', error = :msg WHERE id = :t"),
                {"msg": str(e)[:2000], "t": task_id},
            )
            db.commit()
            raise

    # La banda de incertidumbre (Monte Carlo) no bloquea la activación: va en la cola batch.
    try:
        from core.celery_app import celery_app

        celery_app.send_task(
            TAREA_BANDA, kwargs={"municipio_id": municipio_id, "con_banda": True}, countdown=RETRASO_BANDA_S
        )
        logger.info(
            "Carga de la red %s: banda de confianza encolada en simulacion_batch (empieza en %d s)",
            municipio_codigo,
            RETRASO_BANDA_S,
        )
    except Exception:
        logger.warning("No se pudo encolar la banda de confianza de %s", municipio_codigo, exc_info=True)
    return final_result
