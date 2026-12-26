# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Alembic environment of Aquality (F9).

- The database URL comes from the configuration (`scripts.migrations`) or from
  DATABASE_URL; never from the repository.
- No `target_metadata`: the project uses SQLAlchemy Core with `text()` and has no
  ORM models, so there is no autogeneration. Each revision writes its SQL by hand
  (`op.execute(text(...))` or `alembic/sql/*.sql`).
- Each revision runs in its own transaction: if it fails, the database stays at the
  previous revision.
"""

from __future__ import annotations

import os
from logging.config import fileConfig

from sqlalchemy import pool

from alembic import context
from api.core.connection import build_engine, url_sqlalchemy

config = context.config
if config.config_file_name is not None and not config.attributes.get("sin_logging"):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    try:
        return os.environ["DATABASE_URL"]
    except KeyError as exc:  # a clear message instead of a KeyError
        raise RuntimeError("Defina DATABASE_URL para ejecutar las migraciones") from exc


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: prints the SQL without connecting."""
    context.configure(url=url_sqlalchemy(_url()), literal_binds=True, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
