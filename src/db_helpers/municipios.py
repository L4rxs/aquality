from typing import List, Dict, Optional
from core.database import get_db_cursor

def listar_activos() -> List[Dict]:
    """
    Lista todos los municipios que están actualmente activos en la plataforma.
    """
    with get_db_cursor() as cursor:
        query = "SELECT * FROM municipios WHERE activo = true ORDER BY nombre;"
        cursor.execute(query)
        return cursor.fetchall()

def obtener_por_id(municipio_id: int) -> Optional[Dict]:
    """
    Recupera un municipio específico por su ID.
    """
    with get_db_cursor() as cursor:
        query = "SELECT * FROM municipios WHERE id = %s;"
        cursor.execute(query, (municipio_id,))
        return cursor.fetchone()

def crear(data: Dict) -> Dict:
    """
    Crea un nuevo municipio en la base de datos y retorna el registro insertado.
    """
    with get_db_cursor() as cursor:
        query = """
            INSERT INTO municipios (codigo, nombre, departamento, poblacion, activo)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING *;
        """
        cursor.execute(query, (
            data.get("codigo"),
            data.get("nombre"),
            data.get("departamento"),
            data.get("poblacion"),
            data.get("activo", True)
        ))
        return cursor.fetchone()
