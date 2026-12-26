# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Modelo activo de una red para tareas y para el motor (F11).

Los servicios reciben la sesión (F10b) y usan ``ModelStore`` /
``ruta_activa_en``; las tareas de Celery, el simulador y el importador, que
no siempre tienen una sesión a mano, usan `ruta_activa`.
"""

from __future__ import annotations

from pathlib import Path

from api.core.database import task_session
from api.services.model_versions import Database, ModelNotFound, ModelStore, ModelVersion, legacy_path


def ruta_activa(codigo: str, db: Database | None = None) -> Path:
    """Ruta local del modelo activo de la red, para leerlo (WNTR).

    Si la red no tiene versión, adopta su ``red_activa.inp`` en una transacción
    propia y confirmada (``ModelStore.adoptar``), para no dejar la fila de la red
    bloqueada durante la transacción de quien llama. Si no hay versión ni se pudo
    adoptar, devuelve la ruta anterior a F11 (que puede no existir).
    """
    if db is not None:
        version = _activa(db, codigo)
    else:
        with task_session() as propia:
            version = _activa(propia, codigo)
    if version is None and legacy_path(codigo).is_file():
        try:
            with task_session() as propia:
                version = ModelStore(propia).adopt(codigo)
        except ModelNotFound:
            version = None
    if version is None:
        return legacy_path(codigo)
    return ModelStore.local_path(version)


def _activa(db: Database, codigo: str) -> ModelVersion | None:
    try:
        return ModelStore(db).active_version(codigo)
    except ModelNotFound:
        return None
