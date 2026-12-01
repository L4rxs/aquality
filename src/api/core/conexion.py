# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
URL y *engine* de la base de datos con el driver psycopg 3 (F10b).

Módulo sin efectos al importarse: lo usan la API (`api.core.database`), las
migraciones (`alembic/env.py`, `scripts.migraciones`) y los comandos que
crean bases de prueba, sin exigir que exista DATABASE_URL.

DATABASE_URL se sigue escribiendo como la entiende libpq
(``postgresql://usuario:clave@host:5432/base``), porque también la leen
``pg_dump``, ``psql`` y los scripts de respaldo. Solo al crear el *engine* se
traduce al dialecto ``postgresql+psycopg`` de SQLAlchemy 2. Así no cambia la
configuración de ninguna instalación.
"""

from __future__ import annotations

from typing import Any

import psycopg
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Engine, make_url

DRIVER = "postgresql+psycopg"


def url_sqlalchemy(url: str | URL) -> URL:
    """
    Devuelve la URL con el driver psycopg 3.

    Acepta ``postgres://``, ``postgresql://`` y ``postgresql+<driver>://``
    (URL antiguas con otro driver). Una URL de otro motor se rechaza con un
    mensaje claro.
    """
    u = make_url(url) if isinstance(url, str) else url
    if u.drivername.split("+")[0] not in ("postgres", "postgresql"):
        raise ValueError(f"La URL de la base debe ser de PostgreSQL (recibido: {u.drivername}://…)")
    return u.set(drivername=DRIVER)


def url_libpq(url: str | URL) -> str:
    """URL en el formato de libpq (``postgresql://``), para ``pg_dump`` y ``psql``."""
    u = make_url(url) if isinstance(url, str) else url
    return u.set(drivername="postgresql").render_as_string(hide_password=False)


def crear_engine(url: str | URL, **opciones: Any) -> Engine:
    """
    *Engine* de SQLAlchemy 2 sobre psycopg 3 para ``url`` (ver `url_sqlalchemy`).

    Los parámetros se enlazan en el cliente (``psycopg.ClientCursor``), como
    hacía el driver anterior: el SQL con ``text()`` del proyecto reutiliza un mismo
    parámetro en contextos de tipos distintos (``:u`` como ``varchar`` y en
    ``:u || '@…'``) o en expresiones como ``:x IS NULL``, que con el enlace en
    el servidor fallan con *inconsistent types deduced for parameter*. Los
    valores se siguen citando con las reglas de psycopg (no hay interpolación
    manual) y ``COPY`` funciona igual sobre ese cursor.
    """
    connect_args = {"cursor_factory": psycopg.ClientCursor, **opciones.pop("connect_args", {})}
    return create_engine(url_sqlalchemy(url), connect_args=connect_args, **opciones)
