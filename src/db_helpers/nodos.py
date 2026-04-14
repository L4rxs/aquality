from typing import List, Dict
from core.database import get_db_cursor

def obtener_por_municipio(municipio_id: int) -> List[Dict]:
    """
    Obtiene todos los nodos de un municipio incluyendo sus coordenadas 
    extraídas de la geometría de PostGIS, ordenados por su identificador.
    """
    with get_db_cursor() as cursor:
        query = """
            SELECT 
                n.id, 
                n.municipio_id, 
                n.descripcion, 
                n.elevacion, 
                n.tipo,
                n.activo,
                ST_X(n.geom) as lon,
                ST_Y(n.geom) as lat,
                (
                    SELECT rs.presion 
                    FROM resultados_simulacion rs 
                    WHERE rs.nodo_id = n.id 
                    ORDER BY rs.timestamp DESC 
                    LIMIT 1
                ) as presion_actual
            FROM nodos n
            WHERE n.municipio_id = %s
            ORDER BY n.id;
        """
        cursor.execute(query, (municipio_id,))
        return cursor.fetchall()

def contar_por_municipio(municipio_id: int) -> int:
    """
    Cuenta el total de nodos existentes en un municipio determinado.
    """
    with get_db_cursor() as cursor:
        query = "SELECT COUNT(*) as total FROM nodos WHERE municipio_id = %s;"
        cursor.execute(query, (municipio_id,))
        result = cursor.fetchone()
        return result["total"] if result else 0

def obtener_geojson_municipio(municipio_id: int) -> Dict:
    """
    Recupera los datos geográficos de los nodos de un municipio en formato GeoJSON FeatureCollection.
    Construido puramente llamando a utilidades de PostGIS.
    """
    with get_db_cursor() as cursor:
        query = """
            SELECT json_build_object(
                'type', 'FeatureCollection',
                'features', COALESCE(json_agg(ST_AsGeoJSON(t.*)::json), '[]'::json)
            ) as feature_collection
            FROM (
                SELECT 
                    n.id,
                    n.descripcion,
                    n.elevacion,
                    n.geom,
                    (
                        SELECT rs.presion 
                        FROM resultados_simulacion rs 
                        WHERE rs.nodo_id = n.id 
                        ORDER BY rs.timestamp DESC 
                        LIMIT 1
                    ) as presion_actual
                FROM nodos n
                WHERE n.municipio_id = %s AND n.geom IS NOT NULL
            ) as t;
        """
        cursor.execute(query, (municipio_id,))
        result = cursor.fetchone()
        
        if result and result.get("feature_collection"):
            return result["feature_collection"]
            
        return {
            "type": "FeatureCollection",
            "features": []
        }
