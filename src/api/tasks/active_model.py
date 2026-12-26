# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Active model of a network for tasks and for the engine (F11).

Services receive the session (F10b) and use ``ModelStore`` / ``active_path_in``; the Celery tasks,
the simulator and the importer, which do not always have a session at hand, use `active_path`.
"""

from __future__ import annotations

from pathlib import Path

from api.core.database import task_session
from api.services.model_versions import Database, ModelNotFound, ModelStore, ModelVersion, legacy_path


def active_path(code: str, db: Database | None = None) -> Path:
    """Local path of the network's active model, to read it (WNTR).

    If the network has no version, it adopts its ``red_activa.inp`` in its own committed transaction
    (``ModelStore.adopt``), so the network's row is not locked during the caller's transaction. If there
    is no version and none could be adopted, it returns the path from before F11 (which may not exist).
    """
    if db is not None:
        version = _active(db, code)
    else:
        with task_session() as own:
            version = _active(own, code)
    if version is None and legacy_path(code).is_file():
        try:
            with task_session() as own:
                version = ModelStore(own).adopt(code)
        except ModelNotFound:
            version = None
    if version is None:
        return legacy_path(code)
    return ModelStore.local_path(version)


def _active(db: Database, code: str) -> ModelVersion | None:
    try:
        return ModelStore(db).active_version(code)
    except ModelNotFound:
        return None
