# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Modelo activo de una red para tareas y para el motor (F11).

Los servicios reciben la sesión (F10b) y usan ``ModelStore`` /
``ruta_activa_en``; las tareas de Celery, el simulador y el importador, que
no siempre tienen una sesión a mano, usan `ruta_activa`.
"""

from __future__ import annotations

from pathlib import Path

from api.core.database import sesion_de_tarea
from api.services.modelos import Bd, ModeloNoEncontrado, ModelStore, VersionModelo, ruta_legada


def ruta_activa(codigo: str, db: Bd | None = None) -> Path:
    """Ruta local del modelo activo de la red, para leerlo (WNTR).

    Si la red no tiene versión, adopta su ``red_activa.inp`` en una transacción
    propia y confirmada (``ModelStore.adoptar``), para no dejar la fila de la red
    bloqueada durante la transacción de quien llama. Si no hay versión ni se pudo
    adoptar, devuelve la ruta anterior a F11 (que puede no existir).
    """
    if db is not None:
        version = _activa(db, codigo)
    else:
        with sesion_de_tarea() as propia:
            version = _activa(propia, codigo)
    if version is None and ruta_legada(codigo).is_file():
        try:
            with sesion_de_tarea() as propia:
                version = ModelStore(propia).adoptar(codigo)
        except ModeloNoEncontrado:
            version = None
    if version is None:
        return ruta_legada(codigo)
    return ModelStore.ruta_local(version)


def _activa(db: Bd, codigo: str) -> VersionModelo | None:
    try:
        return ModelStore(db).activo(codigo)
    except ModeloNoEncontrado:
        return None
