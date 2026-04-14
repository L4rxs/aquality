import psycopg2.extras
from typing import List, Dict, Optional
from core.database import get_db_cursor

def crear_registro(municipio_id: int) -> int:
    """
    Crea un registro de cabecera de simulación para un municipio,
    usualmente ejecutado justo antes de correr EPANET.
    Retorna el ID de la simulación creada.
    """
    with get_db_cursor() as cursor:
        query = """
            INSERT INTO simulaciones (municipio_id, timestamp, estado)
            VALUES (%s, CURRENT_TIMESTAMP, 'en_proceso')
            RETURNING id;
        """
        cursor.execute(query, (municipio_id,))
        result = cursor.fetchone()
        return result["id"] if result else -1

def insertar_resultados_bulk(sim_id: int, resultados_list: List[tuple]) -> int:
    """
    Inserta masivamente registros de resultado usando execute_values para rendimiento alto.
    resultados_list debe ser una lista de tuplas: 
    (simulacion_id, nodo_id, timestamp, presion, demanda, calidad, edad_agua)
    Retorna cantidad de filas afectadas.
    """
    with get_db_cursor() as cursor:
        query = """
            INSERT INTO resultados_simulacion
            (simulacion_id, nodo_id, timestamp, presion, demanda, calidad, edad_agua)
            VALUES %s
        """
        psycopg2.extras.execute_values(cursor, query, resultados_list)
        return cursor.rowcount

def listar_ultimas(municipio_id: int, limit: int = 10) -> List[Dict]:
    """
    Obtiene las últimas simulaciones lanzadas para un municipio.
    """
    with get_db_cursor() as cursor:
        query = """
            SELECT * FROM simulaciones 
            WHERE municipio_id = %s
            ORDER BY timestamp DESC
            LIMIT %s;
        """
        cursor.execute(query, (municipio_id, limit))
        return cursor.fetchall()

def obtener_resultados(sim_id: int) -> List[Dict]:
    """
    Obtiene todos los resultados detallados de una simulación específica,
    haciendo join con la tabla 'nodos' para extraer la descripcion.
    """
    with get_db_cursor() as cursor:
        query = """
            SELECT 
                rs.*,
                n.descripcion as nodo_descripcion 
            FROM resultados_simulacion rs
            JOIN nodos n ON rs.nodo_id = n.id
            WHERE rs.simulacion_id = %s
            ORDER BY rs.timestamp ASC, n.id ASC;
        """
        cursor.execute(query, (sim_id,))
        return cursor.fetchall()
