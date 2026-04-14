import psycopg2
from psycopg2.extras import RealDictCursor
from contextlib import contextmanager
from typing import Generator
from core.config import settings

@contextmanager
def get_db_connection() -> Generator[psycopg2.extensions.connection, None, None]:
    """
    Administrador de contexto que proporciona una conexión a base de datos
    usando psycopg2 puro. Garantiza que la conexión se comprometa si tiene éxito
    y se cierre o revierta en caso de error.
    """
    conn = None
    try:
        conn = psycopg2.connect(settings.database_url)
        yield conn
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        raise e
    finally:
        if conn:
            conn.close()

@contextmanager
def get_db_cursor(cursor_factory=RealDictCursor) -> Generator[psycopg2.extensions.cursor, None, None]:
    """
    Administrador de contexto que proporciona un cursor instanciado.
    Por defecto se utiliza RealDictCursor para devolver diccionarios.
    """
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=cursor_factory) as cursor:
            yield cursor
