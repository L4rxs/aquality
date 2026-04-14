from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from psycopg2.extensions import cursor
from schemas.municipio import MunicipioOut, MunicipioBase
from db_helpers import municipios
from api.deps import get_db

router = APIRouter(prefix="/api/v1/municipios", tags=["municipios"])

@router.get("/", response_model=List[MunicipioOut])
def api_listar_activos(db: cursor = Depends(get_db)):
    """Obtiene la lista de municipios activos."""
    results = municipios.listar_activos()
    return results

@router.get("/{id}", response_model=MunicipioOut)
def api_obtener_por_id(id: int, db: cursor = Depends(get_db)):
    """Obtiene el detalle de un municipio por ID."""
    result = municipios.obtener_por_id(id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"Municipio con id {id} no encontrado"
        )
    return result

@router.post("/", response_model=MunicipioOut, status_code=status.HTTP_201_CREATED)
def api_crear(body: MunicipioBase, db: cursor = Depends(get_db)):
    """Crea un nuevo municipio en la plataforma."""
    # Como dictamos en las reglas, trabajamos puramente con funciones auxiliares
    nuevo_municipio = municipios.crear(body.model_dump())
    if not nuevo_municipio:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error al insertar el municipio"
        )
    return nuevo_municipio
