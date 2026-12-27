# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Single access to the database (F10b).

One SQLAlchemy 2 engine with the psycopg 3 driver and one transaction model for the whole
platform: SQLAlchemy Core with ``text()`` and dictionary parameters (section 1.1 of the
master plan). There is no other pool and no direct psycopg connection.

How to get a session:

- **FastAPI routers:** only ``db: Session = Depends(get_db)``. The session closes when the
  request ends; the service commits (``db.commit()``) when it has to.
- **Services (`api/services/`):** receive the session as a parameter; they never open it.
- **Celery tasks, commands and processes without an HTTP request:** the shared context
  manager `task_session`, which commits on a clean exit and rolls back on an exception.
- **Query time limit (E0b):** `limit_statements`, called only by the API process.
- **Organization context (F13):** every transaction sets the RLS mode (`api.core.rls`);
  `system_session` is the only way around it.
- **Bulk loads:** `api.core.bulk_copy` (psycopg 3's binary ``COPY``) on the same session,
  inside the same transaction.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from api.core import rls
from api.core.connection import build_engine

logger = logging.getLogger(__name__)

load_dotenv()

# DATABASE_URL (containers and CI) or DATABASE_URL_HOST (previous name).
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URL_HOST")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL o DATABASE_URL_HOST no encontrada en variables de entorno. "
        "Verificar que existe archivo .env con la configuración."
    )

engine: Engine = build_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,  # detects dropped connections before using them
    pool_recycle=3600,
)

# F13: every transaction sets the RLS organization context (api.core.rls)
rls.install(engine)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


def limit_statements(milliseconds: int, target: Engine = engine) -> None:
    """
    Cuts every statement of the new connections that takes longer than ``milliseconds`` (0 = no limit).

    It goes in the options of each connection: ``ALTER ROLE aquality_rls SET statement_timeout`` has
    no effect with ``set_config('role')``, which is how the RLS role is set. The API process calls
    it when it starts; workers, ``init``, migrations and backups do not, even when they run inside
    the ``api`` container. An operation that legitimately needs longer raises its own limit with
    ``SET LOCAL statement_timeout`` in its transaction.
    """
    if milliseconds <= 0:
        return

    limit = f"-c statement_timeout={milliseconds}"

    @event.listens_for(target, "do_connect")
    def _set_limit(_dialect: Any, _record: Any, _args: Any, params: dict[str, Any]) -> None:
        # SQLAlchemy passes the same dictionary for every connection: it is added only once
        if limit not in params.get("options", ""):
            params["options"] = f"{params.get('options', '')} {limit}".strip()


def get_db() -> Generator[Session]:
    """
    Database session for an endpoint (``Depends(get_db)``).

    The session closes when the request ends, also after an exception; whatever was not
    committed is discarded.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def task_session() -> Iterator[Session]:
    """
    Session for Celery tasks, commands and processes without an HTTP request.

    Commits when the block ends without error and rolls back if it leaves through an
    exception, which propagates. What the block already committed by itself (e.g. a task's
    ``error`` status before re-raising) is kept.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def system_session() -> Iterator[Session]:
    """
    Session in **system** mode (no RLS), like `task_session`.

    Only for what happens before the organization is known or goes through all of them (login,
    session, public verification by fingerprint, visit link by token, beat tasks); each use
    returns only its own data (F13, ADR 0016).
    """
    with rls.context(rls.SYSTEM), task_session() as db:
        yield db


def test_connection() -> bool:
    """True if the database answers ``SELECT 1``."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            return True
    except Exception:
        logger.exception("No se pudo conectar a la base de datos")
        return False
