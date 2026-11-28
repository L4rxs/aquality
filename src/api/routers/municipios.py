# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
from fastapi import APIRouter, Depends, HTTPException, status
from typing import List
from sqlalchemy.orm import Session
from api.schemas.municipio import MunicipioOut, MunicipioBase
from api.services import municipios
from api.deps import get_db
from api.core.security import get_current_user, require_role

router = APIRouter(prefix="/api/v1/municipios", tags=["municipios"])

@router.get("/", response_model=List[MunicipioOut])
def api_listar_activos(
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"]))
):
    """Obtiene la lista de municipios activos."""
    results = municipios.listar_activos()
    return results

@router.get("/{id}", response_model=MunicipioOut)
def api_obtener_por_id(
    id: int, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"]))
):
    """Obtiene el detalle de un municipio por ID."""
    result = municipios.obtener_por_id(id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"Red hidráulica con id {id} no encontrada"
        )
    return result

@router.post("/", response_model=MunicipioOut, status_code=status.HTTP_201_CREATED)
def api_crear(
    body: MunicipioBase, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC estricta
    current_user: dict = Depends(require_role(["admin"]))
):
    """Crea un nuevo municipio en la plataforma."""
    # Como dictamos en las reglas, trabajamos puramente con funciones auxiliares
    nuevo_municipio = municipios.crear(body.model_dump())
    if not nuevo_municipio:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error al insertar el municipio"
        )
    return nuevo_municipio
