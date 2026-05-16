from typing import List, Dict
from api.core.database import SessionLocal
from sqlalchemy import text

def obtener_por_municipio(municipio_id: int) -> List[Dict]:
    """Obtiene todos los nodos de un municipio."""
    with SessionLocal() as db:
        query = text("""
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
                    WHERE rs.nodo_id = n.id AND rs.municipio_id = n.municipio_id
                    ORDER BY rs.timestamp DESC 
                    LIMIT 1
                ) as presion_actual
            FROM nodos n
            WHERE n.municipio_id = :mun_id
            ORDER BY n.id;
        """)
        results = db.execute(query, {"mun_id": municipio_id}).mappings().all()
        return [dict(r) for r in results]

def contar_por_municipio(municipio_id: int) -> int:
    """Cuenta el total de nodos existentes en un municipio determinado."""
    with SessionLocal() as db:
        query = text("SELECT COUNT(*) as total FROM nodos WHERE municipio_id = :mun_id;")
        result = db.execute(query, {"mun_id": municipio_id}).mappings().first()
        return result["total"] if result else 0

def obtener_geojson_municipio(municipio_id: int) -> Dict:
    """Recupera los datos geográficos de los nodos de un municipio en formato GeoJSON FeatureCollection."""
    with SessionLocal() as db:
        query = text("""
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
                        WHERE rs.nodo_id = n.id AND rs.municipio_id = n.municipio_id
                        ORDER BY rs.timestamp DESC 
                        LIMIT 1
                    ) as presion_actual
                FROM nodos n
                WHERE n.municipio_id = :mun_id AND n.geom IS NOT NULL
            ) as t;
        """)
        result = db.execute(query, {"mun_id": municipio_id}).mappings().first()
        if result and result.get("feature_collection"):
            return result["feature_collection"]
        return {"type": "FeatureCollection", "features": []}
