from fastapi import APIRouter, Depends
from typing import List, Dict, Any
from psycopg2.extensions import cursor
from schemas.nodo import NodoOut
from db_helpers import nodos
from api.deps import get_db

router = APIRouter(prefix="/api/v1", tags=["nodos"])

@router.get("/municipios/{municipio_id}/nodos", response_model=List[NodoOut])
def api_obtener_nodos_por_municipio(municipio_id: int, db: cursor = Depends(get_db)):
    """
    Obtiene todos los nodos asociados a un municipio específico, 
    incluyendo su última presión y coordenadas geográficas.
    """
    resultados = nodos.obtener_por_municipio(municipio_id)
    return resultados

@router.get("/municipios/{municipio_id}/nodos/geojson", response_model=Dict[str, Any])
def api_obtener_geojson(municipio_id: int, db: cursor = Depends(get_db)):
    """
    Devuelve los datos espaciales preformateados listos para su uso 
    en un frontend de mapas cartográficos.
    """
    # Función que emplea ST_AsGeoJSON y empaquetamiento json_build_object puramente local de BD
    return nodos.obtener_geojson_municipio(municipio_id)

@router.get("/municipios/{municipio_id}/stats")
def api_estadisticas_municipio(municipio_id: int, db: cursor = Depends(get_db)):
    """Devuelve las estadísticas y cuenta total de nodos del municipio."""
    total = nodos.contar_por_municipio(municipio_id)
    return {"total_nodos": total}
