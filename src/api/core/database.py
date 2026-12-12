# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Acceso único a la base de datos (F10b).

Un solo *engine* de SQLAlchemy 2 con el driver psycopg 3 y un solo modelo de
transacción para toda la plataforma: SQLAlchemy Core con ``text()`` y
parámetros en diccionario (sección 1.1 del plan maestro). No hay otro *pool*
ni conexiones psycopg directas.

Cómo se obtiene una sesión:

- **Routers de FastAPI:** solo ``db: Session = Depends(get_db)``. La sesión se
  cierra al terminar la petición; el servicio confirma (``db.commit()``)
  cuando corresponde.
- **Servicios (`api/services/`):** reciben la sesión como parámetro; nunca la
  abren.
- **Tareas de Celery, comandos y procesos sin petición HTTP:** el *context
  manager* común `sesion_de_tarea`, que confirma al salir sin error y
  revierte si hay una excepción.
- **Contexto de organización (F13):** cada transacción fija el modo de la RLS
  (`api.core.rls`); `sesion_de_sistema` es la única forma de saltarla.
- **Cargas masivas:** `api.core.copia` (``COPY`` binario de psycopg 3) sobre
  la misma sesión, dentro de la misma transacción.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Generator, Iterator
from contextlib import contextmanager

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from api.core import rls
from api.core.conexion import crear_engine

logger = logging.getLogger(__name__)

load_dotenv()

# DATABASE_URL (contenedores y CI) o DATABASE_URL_HOST (nombre anterior).
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URL_HOST")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL o DATABASE_URL_HOST no encontrada en variables de entorno. "
        "Verificar que existe archivo .env con la configuración."
    )

engine: Engine = crear_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,  # detecta conexiones caídas antes de usarlas
    pool_recycle=3600,
)

# F13: cada transacción fija el contexto de organización de la RLS (api.core.rls)
rls.instalar(engine)

SessionLocal = sessionmaker(bind=engine, autoflush=False)


def get_db() -> Generator[Session]:
    """
    Sesión de base de datos para un endpoint (``Depends(get_db)``).

    La sesión se cierra al terminar la petición, también si hubo una
    excepción; lo que no se haya confirmado se descarta.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def sesion_de_tarea() -> Iterator[Session]:
    """
    Sesión para tareas de Celery, comandos y procesos sin petición HTTP.

    Confirma (``commit``) al salir del bloque sin error y revierte
    (``rollback``) si sale por una excepción, que se propaga. Lo que el
    bloque ya confirmó por su cuenta (p. ej. el estado ``error`` de una tarea
    antes de relanzar) se conserva.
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
def sesion_de_sistema() -> Iterator[Session]:
    """
    Sesión en modo **sistema** (sin RLS), como `sesion_de_tarea`.

    Solo para lo que ocurre antes de conocer la organización o recorre todas
    (login, sesión, verificación pública por huella, enlace de visita por token,
    tareas del *beat*); cada uso devuelve solo lo suyo (F13, ADR 0016).
    """
    with rls.contexto(rls.SISTEMA), sesion_de_tarea() as db:
        yield db


def test_connection() -> bool:
    """Devuelve True si la base responde a ``SELECT 1``."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            return True
    except Exception:
        logger.exception("No se pudo conectar a la base de datos")
        return False
