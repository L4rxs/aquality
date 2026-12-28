# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""The owner of the test database (E0c2, ADR 0020).

The suite runs as the application does: the API, the workers and most of the test data go in as
``aquality_app_login``. The owner is only for what the product cannot do on purpose: creating databases and
tables, and removing fictitious rows that the triggers protect. A test never uses it to make the product pass.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from api.core.connection import build_engine
from scripts.migrations import owner_url

OWNER_URL = owner_url()
# To create and drop temporary databases
ADMIN_URL = make_url(OWNER_URL).set(database="postgres").render_as_string(hide_password=False)

engine = build_engine(OWNER_URL, poolclass=NullPool)


@contextmanager
def owner_session() -> Iterator[Session]:
    """Commits at the end of the block; if it fails, it rolls back."""
    with Session(engine) as db, db.begin():
        yield db


def owner_sql(sql: str, **params: object) -> list:
    """Runs one statement as the owner, e.g. on ``organizations``, which the product only reads."""
    with owner_session() as db:
        result = db.execute(text(sql), params)
        return list(result.all()) if result.returns_rows else []


@contextmanager
def without_triggers(*tables: str) -> Iterator[Session]:
    """`owner_session` with the triggers of ``tables`` off, only inside its transaction."""
    with owner_session() as db:
        for table in tables:
            db.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER USER"))
        yield db
        for table in tables:
            db.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER USER"))
