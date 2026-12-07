# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Progreso real de las tareas largas (F24b).

Cada tarea informa la etapa que empieza y el porcentaje que lleva hecho, con
etapas que corresponden a trabajo real (leer el modelo, simular, construir el
PDF…), nunca a un temporizador. ``GET /api/v1/tareas/{id}`` devuelve
``progress``, ``etapa`` y ``mensaje`` y la interfaz los dibuja en
``BarraProgreso``.

Es tolerante: sin tarea de Celery (llamada directa en pruebas) no hace nada, y
un fallo al escribir el estado no interrumpe el trabajo.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def informar(tarea: Any, porcentaje: int, etapa: str, mensaje: str) -> None:
    """Publica ``{progress, etapa, mensaje}`` en el estado ``IN_PROGRESS`` de la tarea."""
    if tarea is None or not getattr(getattr(tarea, "request", None), "id", None):
        return
    try:
        tarea.update_state(
            state="IN_PROGRESS",
            meta={"progress": max(0, min(100, int(porcentaje))), "etapa": etapa, "mensaje": mensaje},
        )
    except Exception:  # el progreso es informativo: nunca debe tumbar la tarea
        logger.warning("No se pudo publicar el progreso de la tarea (%s)", etapa, exc_info=True)
