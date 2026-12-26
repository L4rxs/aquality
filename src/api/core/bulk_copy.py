# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Cargas masivas con ``COPY`` binario de psycopg 3 (F10b).

Para escribir miles de filas (resultados de simulación, nodos y tuberías de
una red importada) se usa ``COPY … FROM STDIN (FORMAT BINARY)`` en vez de un
``INSERT`` por fila. Corre sobre la conexión de la misma sesión de
SQLAlchemy, así que queda en la misma transacción que el resto del trabajo:
si algo falla después, el ``rollback`` también deshace la carga.

``COPY`` no admite ``ON CONFLICT``. El patrón para un *upsert* es:

1. `crear_tabla_temporal` (``ON COMMIT DROP``) con solo las columnas que se
   cargan;
2. `copiar_filas` a esa tabla;
3. un ``INSERT … SELECT … ON CONFLICT`` con ``text()`` desde la temporal.

Los nombres de tablas y columnas se citan con ``psycopg.sql.Identifier`` y
los tipos se validan contra una lista cerrada: aquí nunca entra texto del
usuario como SQL.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, cast

import psycopg
from psycopg import Connection as ConexionPsycopg
from psycopg import sql
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

# Tipos de PostgreSQL admitidos en las columnas de carga (COPY binario exige
# declarar el tipo de cada columna).
TIPOS_PERMITIDOS = frozenset(
    {"text", "integer", "bigint", "float8", "numeric", "boolean", "timestamptz", "jsonb", "date"}
)

Columnas = Sequence[tuple[str, str]]


def _conexion_psycopg(db: Session) -> ConexionPsycopg[Any]:
    """Conexión psycopg 3 de la transacción en curso de la sesión."""
    return cast(ConexionPsycopg[Any], db.connection().connection.driver_connection)


def _validar(columnas: Columnas) -> None:
    if not columnas:
        raise ValueError("La carga necesita al menos una columna")
    for nombre, tipo in columnas:
        if tipo not in TIPOS_PERMITIDOS:
            raise ValueError(f"Tipo de columna no admitido en la carga: {tipo} ({nombre})")


def crear_tabla_temporal(db: Session, nombre: str, columnas: Columnas) -> None:
    """
    Crea la tabla temporal ``nombre`` con ``columnas`` (nombre, tipo).

    Se borra sola al confirmar o revertir la transacción (``ON COMMIT DROP``).
    Si ya existe en esta transacción, se vacía.
    """
    _validar(columnas)
    definicion = sql.SQL(", ").join(sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(t)) for c, t in columnas)
    with _conexion_psycopg(db).cursor() as cur:
        cur.execute(
            sql.SQL("CREATE TEMP TABLE IF NOT EXISTS {} ({}) ON COMMIT DROP").format(sql.Identifier(nombre), definicion)
        )
        cur.execute(sql.SQL("TRUNCATE {}").format(sql.Identifier(nombre)))


def copiar_filas(db: Session, tabla: str, columnas: Columnas, filas: Iterable[Sequence[Any]]) -> int:
    """
    Escribe ``filas`` en ``tabla`` con ``COPY`` binario y devuelve cuántas.

    Cada fila trae los valores en el orden de ``columnas``; ``None`` es NULL.
    """
    _validar(columnas)
    nombres = sql.SQL(", ").join(sql.Identifier(c) for c, _ in columnas)
    sentencia = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT BINARY)").format(sql.Identifier(tabla), nombres)
    n = 0
    conexion = _conexion_psycopg(db)
    try:
        with conexion.cursor() as cur, cur.copy(sentencia) as copia:
            copia.set_types([t for _, t in columnas])
            for fila in filas:
                copia.write_row(fila)
                n += 1
    except psycopg.Error as exc:
        # Mismas excepciones que el resto de la capa (IntegrityError, DataError…)
        raise DBAPIError.instance(sentencia.as_string(conexion), None, exc, psycopg.Error) from exc
    return n
