# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import logging
import psycopg2
from src.core.config import get_database_url

logger = logging.getLogger(__name__)

def get_connection():
    """Devuelve una nueva conexión a la base de datos"""
    return psycopg2.connect(get_database_url())

def check_database() -> bool:
    """Verifica la conexion a la base de datos y la estructura requerida"""
    try:
        conn = get_connection()
        cur = conn.cursor()

        # Verificar PostGIS
        cur.execute("SELECT PostGIS_Version()")
        postgis_version = cur.fetchone()[0]
        logger.info(f"PostGIS: {postgis_version}")

        # Verificar tablas
        cur.execute("""
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name IN ('municipios', 'nodos', 'tuberias')
        """)
        tables_count = cur.fetchone()[0]
        logger.info(f"Tablas del sistema: {tables_count}/3")

        # Verificar municipios activos
        cur.execute("SELECT COUNT(*) FROM municipios WHERE activo = TRUE")
        muni_count = cur.fetchone()[0]
        logger.info(f"Municipios activos: {muni_count}")

        # Verificar nodos
        cur.execute("SELECT COUNT(*) FROM nodos")
        nodos_count = cur.fetchone()[0]
        logger.info(f"Nodos en base de datos: {nodos_count}")

        # Verificar simulaciones recientes
        cur.execute("""
            SELECT MAX(timestamp) FROM resultados_simulacion
        """)
        last_sim = cur.fetchone()[0]
        if last_sim:
            logger.info(f"Ultima simulacion: {last_sim}")
        else:
            logger.warning("No hay simulaciones en la base de datos")

        cur.close()
        conn.close()
        return True

    except Exception as e:
        logger.error(f"Error conectando a la base de datos: {e}")
        return False

def get_municipio_id(conn, municipio_codigo: str) -> int:
    """Obtiene el ID del municipio por su codigo"""
    cur = conn.cursor()
    cur.execute("SELECT id FROM municipios WHERE codigo = %s", (municipio_codigo,))
    row = cur.fetchone()
    cur.close()
    
    if not row:
        raise ValueError(
            f"Municipio '{municipio_codigo}' no encontrado en la base de datos."
        )
        
    return row[0]
