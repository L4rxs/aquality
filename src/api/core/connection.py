# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Database URL and engine with the psycopg 3 driver (F10b).

Importing this module has no side effects: the API (`api.core.database`), the migrations
(`alembic/env.py`, `scripts.migrations`) and the commands that create test databases use
it without requiring DATABASE_URL to exist.

DATABASE_URL is still written the way libpq understands it
(``postgresql://user:password@host:5432/base``), because ``pg_dump``, ``psql`` and the
backup scripts read it too. It is only translated to SQLAlchemy 2's
``postgresql+psycopg`` dialect when the engine is created, so no installation has to
change its configuration.
"""

from __future__ import annotations

from typing import Any

import psycopg
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url

DRIVER = "postgresql+psycopg"


def url_sqlalchemy(url: str | URL) -> URL:
    """
    Returns the URL with the psycopg 3 driver.

    Accepts ``postgres://``, ``postgresql://`` and ``postgresql+<driver>://`` (old URLs with
    another driver). A URL of another database engine is rejected with a clear message.
    """
    u = make_url(url) if isinstance(url, str) else url
    if u.drivername.split("+")[0] not in ("postgres", "postgresql"):
        raise ValueError(f"La URL de la base debe ser de PostgreSQL (recibido: {u.drivername}://…)")
    return u.set(drivername=DRIVER)


def url_libpq(url: str | URL) -> str:
    """URL in libpq format (``postgresql://``), for ``pg_dump`` and ``psql``."""
    u = make_url(url) if isinstance(url, str) else url
    return u.set(drivername="postgresql").render_as_string(hide_password=False)


def build_engine(url: str | URL, **options: Any) -> Engine:
    """
    SQLAlchemy 2 engine over psycopg 3 for ``url`` (see `url_sqlalchemy`).

    Parameters are bound on the client (``psycopg.ClientCursor``), as the previous driver
    did: the project's ``text()`` SQL reuses one parameter in contexts of different types
    (``:u`` as ``varchar`` and in ``:u || '@…'``) or in expressions such as ``:x IS NULL``,
    which fail with *inconsistent types deduced for parameter* when bound on the server.
    Values are still quoted by psycopg's rules (there is no manual interpolation) and
    ``COPY`` works the same on that cursor.
    """
    connect_args = {"cursor_factory": psycopg.ClientCursor, **options.pop("connect_args", {})}
    return create_engine(url_sqlalchemy(url), connect_args=connect_args, **options)
