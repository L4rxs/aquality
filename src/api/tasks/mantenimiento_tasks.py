# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Limpieza de tareas colgadas (F3, beat cada 5 min, cola general).

Si un worker muere a mitad de una tarea, su registro queda en pendiente o
ejecutando. Aquí se marca ``error`` en lo que lleve más del doble de su límite
de tiempo sin terminar, con un mensaje que lo dice. Si Celery reentrega el
mensaje después, ``TareaRastreada`` lo reintenta y el registro vuelve a
avanzar; si se agotan las reentregas, queda en error de forma explícita.
"""

import logging
from collections.abc import Iterable
from datetime import datetime

from celery import shared_task
from sqlalchemy import text

from api.core.database import engine
from core.celery_app import limite_tarea
from core.tareas import marcar_dominio_error

logger = logging.getLogger(__name__)

TAREA_AUDITORIA = "api.tasks.auditoria_tasks.ejecutar_auditoria_task"
TAREA_CALIBRACION = "api.tasks.calibration.run_calibration_pipeline"
TAREA_ESCENARIO = "api.tasks.scenarios.run_scenario_simulation"
TAREA_SIMULAR_ORDEN = "api.tasks.scada_tasks.simular_antes_de_operar"


def _mensaje(segundos: int) -> str:
    return (
        f"Sin respuesta del worker durante más de {segundos} s (2× el límite de la tarea): "
        f"se marcó como error. Si el worker se reinicia, la tarea se reintenta."
    )


def limpiar(ahora: datetime | None = None, ambito: dict[str, Iterable] | None = None) -> dict[str, int]:
    """
    Marca error en los registros vencidos. ``ahora`` permite fijar el reloj en
    pruebas; por defecto es la hora de la base.

    ``ambito`` (solo pruebas) limita la limpieza a los registros indicados:
    ``{"tareas_async": [task_id…], "auditoria_corridas": [id…], "calibraciones": [id…],
    "comandos_scada": [id…]}``.
    Una clave ausente equivale a una lista vacía. Así un test con el reloj
    adelantado no marca en error las filas abiertas ajenas de la base donde
    corre. El *beat* llama sin ``ambito``: limpia todo.
    """
    todo = ambito is None
    ambito = ambito or {}
    params = {
        "ahora": ahora,
        "todo": todo,
        "ids_tareas": [str(i) for i in ambito.get("tareas_async", [])],
        "ids_runs": [int(i) for i in ambito.get("auditoria_corridas", [])],
        "ids_cal": [int(i) for i in ambito.get("calibraciones", [])],
        "ids_cmd": [int(i) for i in ambito.get("comandos_scada", [])],
    }
    reloj = "COALESCE(CAST(:ahora AS timestamptz), NOW())"
    lim_aud = limite_tarea(TAREA_AUDITORIA)
    lim_cal = limite_tarea(TAREA_CALIBRACION)
    lim_def = limite_tarea("")
    lim_orden = limite_tarea(TAREA_SIMULAR_ORDEN)
    conteo = {"tareas_async": 0, "auditoria_corridas": 0, "calibraciones": 0, "escenarios": 0, "comandos_scada": 0}

    with engine.begin() as conn:
        # 1. tareas_async: cada fila con su propio límite (guardado al encolar)
        vencidas = (
            conn.execute(
                text(f"""
            UPDATE tareas_async
               SET estado = 'FAILED',
                   error = 'Sin respuesta del worker durante más de ' || (2 * COALESCE(limite_s, :lim_def))
                           || ' s (2× el límite de la tarea): se marcó como error. '
                           || 'Si el worker se reinicia, la tarea se reintenta.',
                   actualizado_en = NOW()
             WHERE estado IN ('PENDIENTE', 'PENDING', 'IN_PROGRESS')
               AND (:todo OR id = ANY(CAST(:ids_tareas AS text[])))
               AND COALESCE(iniciado_en, creado_en)
                   < {reloj} - make_interval(secs => 2 * COALESCE(limite_s, :lim_def))
         RETURNING id, tipo_tarea, referencia_id, error
        """),
                {**params, "lim_def": lim_def},
            )
            .mappings()
            .all()
        )
        conteo["tareas_async"] = len(vencidas)
        for v in vencidas:
            marcar_dominio_error(conn, v["id"], v["error"])
            if v["tipo_tarea"] == "escenario":
                conteo["escenarios"] += conn.execute(
                    text("""
                    UPDATE escenarios SET estado = 'error', notas_resultado = :e
                     WHERE id = :id AND estado = 'simulando'
                """),
                    {"id": v["referencia_id"], "e": v["error"]},
                ).rowcount

        # 2. auditoria_corridas sin fila en tareas_async (anteriores a F3) o ya vencidos
        proyectos = (
            conn.execute(
                text(f"""
            UPDATE auditoria_corridas
               SET estado = 'error', error = :e, completado_en = NOW()
             WHERE estado IN ('pendiente', 'ejecutando')
               AND (:todo OR id = ANY(CAST(:ids_runs AS int[])))
               AND iniciado_en < {reloj} - make_interval(secs => :s)
         RETURNING project_id
        """),
                {**params, "s": 2 * lim_aud, "e": _mensaje(2 * lim_aud)},
            )
            .scalars()
            .all()
        )
        conteo["auditoria_corridas"] = len(proyectos)
        if proyectos:
            conn.execute(
                text("""
                UPDATE auditoria_proyectos p SET estado = 'error'
                 WHERE p.id = ANY(:ids) AND p.estado = 'auditando'
                   AND NOT EXISTS (SELECT 1 FROM auditoria_corridas r
                                    WHERE r.project_id = p.id AND r.estado IN ('pendiente', 'ejecutando'))
            """),
                {"ids": list(proyectos)},
            )

        # 3. calibraciones en curso vencidas
        conteo["calibraciones"] += conn.execute(
            text(f"""
            UPDATE calibraciones SET estado = 'error', completado_en = NOW()
             WHERE estado = 'ejecutando'
               AND (:todo OR id = ANY(CAST(:ids_cal AS int[])))
               AND creado_en < {reloj} - make_interval(secs => :s)
        """),
            {**params, "s": 2 * lim_cal},
        ).rowcount

        # 4. F24c (D-M2-10): órdenes de telecontrol sin simulación previa (el worker no la tomó
        # o murió). Antes quedaban "SIMULANDO" para siempre; se rechazan con el motivo y se
        # pueden volver a solicitar. Nunca se ejecutan sin simulación.
        conteo["comandos_scada"] = conn.execute(
            text(f"""
            UPDATE comandos_scada
               SET estado = 'rechazado', motivo_rechazo = :e
             WHERE estado = 'pendiente_simulacion'
               AND (:todo OR id = ANY(CAST(:ids_cmd AS int[])))
               AND creado_en < {reloj} - make_interval(secs => :s)
        """),
            {
                **params,
                "s": 2 * lim_orden,
                "e": f"Venció: sin simulación previa en {2 * lim_orden} s. No se ejecutó; vuelva a solicitarla.",
            },
        ).rowcount

    if any(conteo.values()):
        logger.warning("[LIMPIEZA] Registros colgados marcados como error: %s", conteo)
    return conteo


@shared_task(name="api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas")
def limpiar_tareas_colgadas() -> dict[str, int]:
    return limpiar()
