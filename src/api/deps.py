from typing import Generator
import psycopg2
from core.database import get_db_cursor

async def get_db() -> Generator[psycopg2.extensions.cursor, None, None]:
    """
    Dependencia genérica de inyección para FastAPI que prové un
    contexto de base de datos a los endpoints a través de un generator de python.
    """
    with get_db_cursor() as cursor:
        yield cursor
