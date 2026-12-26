# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Entorno de Alembic de Aquality (F9).

- La URL de la base sale de la configuración (`scripts.migraciones`) o de
  DATABASE_URL; nunca del repositorio.
- Sin `target_metadata`: el proyecto usa SQLAlchemy Core con `text()` y no
  tiene modelos ORM, así que no hay autogeneración. Cada revisión escribe su
  SQL a mano (`op.execute(text(...))` o `alembic/sql/*.sql`).
- Cada revisión corre en su propia transacción: si falla, la base queda en la
  revisión anterior.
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
    except KeyError as exc:  # mensaje claro en vez de un KeyError
        raise RuntimeError("Defina DATABASE_URL para ejecutar las migraciones") from exc


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: imprime el SQL sin conectarse."""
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
