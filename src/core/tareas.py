# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Tareas Celery rastreadas (F3).

Una tarea que pide un usuario se registra en `tareas_async` ANTES de enviarse
(`encolar`), con un task_id generado aquí. Así el worker nunca la encuentra
sin registro y la limpieza periódica puede ver las que quedaron colgadas.

`TareaRastreada` es la clase base de TODAS las tareas (``task_cls`` de la app):

- al empezar suma un intento en Redis (por task_id y número de reintento) y
  en `tareas_async`, y pasa el registro a IN_PROGRESS;
- si el registro ya está COMPLETED (reentrega de una tarea que sí terminó)
  devuelve el resultado guardado sin repetir el trabajo;
- si Celery la reentregó más de ``CELERY_MAX_REENTREGAS`` veces (el worker
  murió en cada intento) la marca como error de forma explícita y no la corre;
- al terminar marca COMPLETED o FAILED (antes de que Celery guarde el
  resultado) y, si falla, pasa a `error` el registro de dominio ligado al
  mismo task_id (`auditoria_corridas`, `calibraciones`).

F13: cada tarea viaja con el contexto de organización de quien la encola (cabeceras
``aq_*``) y corre en él; las del *beat* corren en modo sistema (`contexto_de_tarea`).

La limpieza de las tareas que se quedan sin respuesta vive en
`api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas`.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from celery import Task
from celery.exceptions import Ignore, Reject, Retry
from celery.signals import before_task_publish
from sqlalchemy import text

from api.core import rls

logger = logging.getLogger(__name__)

# Estados de tareas_async (vocabulario existente: el frontend los lee tal cual)
PENDIENTE = "PENDIENTE"
EN_CURSO = "IN_PROGRESS"
COMPLETADA = "COMPLETED"
FALLIDA = "FAILED"
ESTADOS_ABIERTOS = ("PENDIENTE", "PENDING", "IN_PROGRESS")

_TTL_CONTADOR_S = 3 * 24 * 3600


class TareaAbandonada(RuntimeError):
    """La tarea se reentregó demasiadas veces: el worker murió en cada intento."""


def max_reentregas() -> int:
    return int(os.getenv("CELERY_MAX_REENTREGAS", "2"))


def _engine():
    from api.core.database import engine

    return engine


@lru_cache(maxsize=2)
def _cliente_redis(url: str):
    import redis

    return redis.Redis.from_url(url, socket_timeout=5)


def _redis():
    """Cliente de Redis del proceso (S0, P2-03): uno por URL, no un *pool* nuevo en cada tarea.

    redis-py descarta las conexiones heredadas tras un *fork*, así que los hijos del worker
    (prefork) abren las suyas.
    """
    from core.config import settings

    return _cliente_redis(settings.redis_url)


def _json(valor: Any) -> str | None:
    if valor is None:
        return None
    try:
        return json.dumps(valor, default=str)
    except TypeError, ValueError:
        return json.dumps({"valor": str(valor)})


# ─── Registro y encolado ────────────────────────────────────────────────────


def registrar(db, task_id: str, nombre: str, tipo: str, referencia_id: int, red_id: int | None) -> None:
    """Inserta el registro PENDIENTE de una tarea. Un task_id repetido no duplica."""
    from core.celery_app import limite_tarea

    db.execute(
        text("""
        INSERT INTO tareas_async (id, tipo_tarea, referencia_id, red_id, estado,
                                  nombre_tarea, limite_s)
        VALUES (:id, :tipo, :ref, :mun, 'PENDIENTE', :nombre, :lim)
        ON CONFLICT (id) DO NOTHING
    """),
        {
            "id": task_id,
            "tipo": tipo,
            "ref": referencia_id,
            "mun": red_id,
            "nombre": nombre,
            "lim": limite_tarea(nombre),
        },
    )


def encolar(
    db,
    nombre: str,
    *,
    tipo: str,
    referencia_id: int,
    red_id: int | None,
    args: Iterable | None = None,
    kwargs: dict | None = None,
    task_id: str | None = None,
    antes_de_enviar=None,
) -> str:
    """
    Registra la tarea en tareas_async, confirma y la envía a Celery.

    La cola la decide `task_routes` (única fuente de verdad). ``antes_de_enviar``
    recibe el task_id para guardar en la misma transacción el vínculo con un
    registro de dominio (p. ej. ``auditoria_corridas.task_id``). Si el broker falla, el
    registro queda FAILED y la excepción se propaga.
    """
    from core.celery_app import celery_app

    tid = task_id or str(uuid.uuid4())
    registrar(db, tid, nombre, tipo, referencia_id, red_id)
    if antes_de_enviar is not None:
        antes_de_enviar(tid)
    db.commit()
    try:
        celery_app.send_task(nombre, args=list(args or []), kwargs=dict(kwargs or {}), task_id=tid)
    except Exception as exc:
        db.rollback()
        marcar_error(tid, f"No se pudo encolar la tarea: {exc}")
        raise
    return tid


# ─── Transiciones de estado ─────────────────────────────────────────────────


def _iniciar(task_id: str, nombre: str) -> dict | None:
    with _engine().begin() as conn:
        fila = (
            conn.execute(
                text("""
            UPDATE tareas_async
               SET estado = CASE WHEN estado = 'COMPLETED' THEN estado ELSE 'IN_PROGRESS' END,
                   intentos = intentos + 1,
                   iniciado_en = CASE WHEN estado = 'COMPLETED' THEN iniciado_en ELSE NOW() END,
                   nombre_tarea = COALESCE(nombre_tarea, :nombre),
                   error = CASE WHEN estado = 'COMPLETED' THEN error ELSE NULL END,
                   actualizado_en = NOW()
             WHERE id = :id
         RETURNING estado, resultado, intentos
        """),
                {"id": task_id, "nombre": nombre},
            )
            .mappings()
            .first()
        )
    return dict(fila) if fila else None


def marcar_completada(task_id: str, resultado: Any) -> None:
    with _engine().begin() as conn:
        conn.execute(
            text("""
            UPDATE tareas_async
               SET estado = 'COMPLETED', resultado = CAST(:res AS JSONB), error = NULL,
                   actualizado_en = NOW()
             WHERE id = :id
        """),
            {"id": task_id, "res": _json(resultado)},
        )


def marcar_error(task_id: str, mensaje: str) -> None:
    """FAILED en tareas_async y `error` en el registro de dominio con ese task_id."""
    msg = (mensaje or "Error sin detalle")[:2000]
    with _engine().begin() as conn:
        conn.execute(
            text("""
            UPDATE tareas_async SET estado = 'FAILED', error = :e, actualizado_en = NOW()
             WHERE id = :id AND estado <> 'COMPLETED'
        """),
            {"id": task_id, "e": msg},
        )
        marcar_dominio_error(conn, task_id, msg)


def marcar_dominio_error(conn, task_id: str, mensaje: str) -> None:
    """Pasa a `error` los registros abiertos de auditoría, calibración y plan de visita del task_id."""
    proyectos = (
        conn.execute(
            text("""
        UPDATE auditoria_corridas SET estado = 'error', error = :e, completado_en = NOW()
         WHERE task_id = :t AND estado IN ('pendiente', 'ejecutando')
     RETURNING project_id
    """),
            {"t": task_id, "e": mensaje},
        )
        .scalars()
        .all()
    )
    if proyectos:
        conn.execute(
            text("""
            UPDATE auditoria_proyectos SET estado = 'error'
             WHERE id = ANY(:ids) AND estado = 'auditando'
        """),
            {"ids": list(proyectos)},
        )
    conn.execute(
        text("""
        UPDATE calibraciones SET estado = 'error', completado_en = NOW()
         WHERE task_id = :t AND estado = 'ejecutando'
    """),
        {"t": task_id},
    )
    # F12: la simulación de un plan de visita que no terminó deja el plan en
    # "Sin simulación para esa hora" con el motivo (nunca un valor estimado).
    conn.execute(
        text("""
        UPDATE planes_visita SET simulacion_estado = 'error', simulacion_error = :e
         WHERE simulacion_task_id = :t AND simulacion_estado IN ('pendiente', 'ejecutando')
    """),
        {"t": task_id, "e": mensaje},
    )


def _contar_ejecucion(task_id: str, reintento: int) -> int | None:
    """Ejecuciones de este task_id en este reintento (Redis). None si Redis falla."""
    clave = f"aq:celery:ejecuciones:{task_id}:{reintento}"
    try:
        cli = _redis()
        n = cli.incr(clave)
        cli.expire(clave, _TTL_CONTADOR_S)
        return int(n)
    except Exception as exc:  # sin Redis tampoco hay broker: no bloquear la tarea
        logger.warning("[TAREAS] No se pudo contar la ejecución de %s: %s", task_id, exc, exc_info=True)
        return None


def _resultado_fallido(retval: Any) -> str | None:
    """Algunas tareas devuelven {'estado': 'error', 'mensaje': ...} en vez de lanzar."""
    if isinstance(retval, dict) and retval.get("estado") in ("error", "simulacion_fallida"):
        return str(retval.get("mensaje") or retval.get("error") or "La tarea terminó con error")
    return None


# ─── Contexto de organización (F13, ADR 0016) ───────────────────────────────


@before_task_publish.connect
def _adjuntar_contexto(sender=None, headers=None, **_kwargs) -> None:
    """Cada tarea publicada lleva el contexto de organización de quien la encola."""
    if headers is None:
        return
    c = rls.actual()
    if c.modo != "cerrado" and "aq_modo" not in headers:
        headers.update(c.cabeceras())


def contexto_de_tarea(tarea: Task) -> rls.Contexto:
    """
    Contexto en que corre una tarea: el que viajó en sus cabeceras; si no trae, el
    modo sistema para las tareas del *beat* (recorren todas las organizaciones) y,
    para las demás, el del proceso (cerrado en los workers: falla cerrado).
    """
    peticion = tarea.request
    cabeceras = {k: getattr(peticion, k, None) for k in ("aq_modo", "aq_organizacion_id", "aq_usuario_id")}
    if not cabeceras["aq_modo"] and isinstance(getattr(peticion, "headers", None), dict):
        cabeceras = {k: peticion.headers.get(k) for k in cabeceras}
    c = rls.desde_cabeceras(cabeceras)
    if c is not None:
        return c
    from core.celery_app import TAREAS_SISTEMA

    if tarea.name in TAREAS_SISTEMA:
        return rls.SISTEMA
    return rls.actual()


class TareaRastreada(Task):
    """Base de todas las tareas: estado, intentos, idempotencia y error explícito."""

    def __call__(self, *args, **kwargs):
        task_id = getattr(self.request, "id", None)
        if not task_id:  # llamada directa como función (tests): sin seguimiento
            return super().__call__(*args, **kwargs)
        # F13: toda la tarea (también su seguimiento en tareas_async) en su organización
        with rls.contexto(contexto_de_tarea(self)):
            return self._ejecutar_rastreada(task_id, *args, **kwargs)

    def _ejecutar_rastreada(self, task_id: str, *args, **kwargs):
        reintento = int(getattr(self.request, "retries", 0) or 0)
        ejecuciones = _contar_ejecucion(task_id, reintento)

        registro = None
        try:
            registro = _iniciar(task_id, self.name)
        except Exception as exc:
            logger.warning("[TAREAS] No se pudo registrar el inicio de %s: %s", task_id, exc, exc_info=True)

        if registro and registro["estado"] == COMPLETADA:
            logger.info("[TAREAS] %s (%s) ya estaba completada: no se repite", self.name, task_id)
            return registro["resultado"]

        if ejecuciones is not None and ejecuciones > 1 + max_reentregas():
            mensaje = (
                f"Tarea abandonada: el worker se detuvo en {ejecuciones - 1} intentos "
                f"seguidos. No se reintenta más; revise el worker y vuelva a lanzarla."
            )
            logger.error("[TAREAS] %s (%s): %s", self.name, task_id, mensaje)
            self._registrar_error(task_id, f"TareaAbandonada: {mensaje}")
            raise TareaAbandonada(mensaje)

        if ejecuciones and ejecuciones > 1:
            logger.warning(
                "[TAREAS] %s (%s): reentrega n.º %d tras perder el worker", self.name, task_id, ejecuciones - 1
            )

        # El fin se registra AQUÍ, antes de que Celery guarde el resultado en el
        # backend. Si el proceso muere entre ambos pasos, Celery no ve SUCCESS,
        # reentrega el mensaje y la reentrega encuentra el registro COMPLETED.
        # (Con on_success, un proceso muerto justo después de guardar SUCCESS
        # dejaba el registro en IN_PROGRESS para siempre.)
        try:
            resultado = super().__call__(*args, **kwargs)
        except Retry, Ignore, Reject:
            raise
        except BaseException as exc:
            self._registrar_error(task_id, f"{type(exc).__name__}: {exc}")
            raise
        fallo = _resultado_fallido(resultado)
        if fallo:
            _registrar(marcar_error, task_id, fallo)
        else:
            _registrar(marcar_completada, task_id, resultado)
        return resultado

    def _registrar_error(self, task_id: str, mensaje: str) -> None:
        """Guarda el error antes que Celery y lo anota para que `on_failure` no lo escriba otra vez."""
        self.request.aq_error_registrado = _registrar(marcar_error, task_id, mensaje)

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        # Fallos fuera de la ejecución (p. ej. el worker murió) o si __call__ no pudo
        # registrar el error. Lo ya registrado no se repite (S0, P2-07).
        if getattr(self.request, "aq_error_registrado", False):
            return
        with rls.contexto(contexto_de_tarea(self)):
            _registrar(marcar_error, task_id, f"{type(exc).__name__}: {exc}")


def _registrar(funcion, task_id: str, valor: Any) -> bool:
    """Escribe el estado de la tarea; False si no se pudo."""
    try:
        funcion(task_id, valor)
        return True
    except Exception as exc:  # el seguimiento nunca tumba la tarea
        logger.warning("[TAREAS] No se pudo registrar el estado de %s: %s", task_id, exc, exc_info=True)
        return False
