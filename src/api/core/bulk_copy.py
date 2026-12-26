# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Bulk loads with psycopg 3's binary ``COPY`` (F10b).

Thousands of rows (simulation results, nodes and pipes of an imported network) are
written with ``COPY … FROM STDIN (FORMAT BINARY)`` instead of one ``INSERT`` per row.
It runs on the connection of the same SQLAlchemy session, so it is part of the same
transaction as the rest of the work: if something fails later, the ``rollback`` also
undoes the load.

``COPY`` has no ``ON CONFLICT``. The pattern for an *upsert* is:

1. `create_temp_table` (``ON COMMIT DROP``) with only the columns being loaded;
2. `copy_rows` into that table;
3. an ``INSERT … SELECT … ON CONFLICT`` with ``text()`` from the temporary table.

Table and column names are quoted with ``psycopg.sql.Identifier`` and types are checked
against a closed list: user text never gets here as SQL.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, cast

import psycopg
from psycopg import Connection as PsycopgConnection
from psycopg import sql
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

# PostgreSQL types allowed in the loaded columns (binary COPY requires declaring each column's type).
ALLOWED_TYPES = frozenset({"text", "integer", "bigint", "float8", "numeric", "boolean", "timestamptz", "jsonb", "date"})

Columns = Sequence[tuple[str, str]]


def _psycopg_connection(db: Session) -> PsycopgConnection[Any]:
    """psycopg 3 connection of the session's current transaction."""
    return cast(PsycopgConnection[Any], db.connection().connection.driver_connection)


def _validate(columns: Columns) -> None:
    if not columns:
        raise ValueError("La carga necesita al menos una columna")
    for name, kind in columns:
        if kind not in ALLOWED_TYPES:
            raise ValueError(f"Tipo de columna no admitido en la carga: {kind} ({name})")


def create_temp_table(db: Session, name: str, columns: Columns) -> None:
    """
    Creates the temporary table ``name`` with ``columns`` (name, type).

    It is dropped when the transaction commits or rolls back (``ON COMMIT DROP``).
    If it already exists in this transaction, it is emptied.
    """
    _validate(columns)
    definition = sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(t)) for c, t in columns)
    with _psycopg_connection(db).cursor() as cur:
        cur.execute(
            sql.SQL("CREATE TEMP TABLE IF NOT EXISTS {} ({}) ON COMMIT DROP").format(sql.Identifier(name), definition)
        )
        cur.execute(sql.SQL("TRUNCATE {}").format(sql.Identifier(name)))


def copy_rows(db: Session, table: str, columns: Columns, rows: Iterable[Sequence[Any]]) -> int:
    """
    Writes ``rows`` into ``table`` with binary ``COPY`` and returns how many.

    Each row has its values in the order of ``columns``; ``None`` is NULL.
    """
    _validate(columns)
    names = sql.SQL(", ").join(sql.Identifier(c) for c, _ in columns)
    sql_statement = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT BINARY)").format(sql.Identifier(table), names)
    n = 0
    connection = _psycopg_connection(db)
    try:
        with connection.cursor() as cur, cur.copy(sql_statement) as copied:
            copied.set_types([t for _, t in columns])
            for row in rows:
                copied.write_row(row)
                n += 1
    except psycopg.Error as exc:
        # Same exceptions as the rest of the layer (IntegrityError, DataError…)
        raise DBAPIError.instance(sql_statement.as_string(connection), None, exc, psycopg.Error) from exc
    return n
