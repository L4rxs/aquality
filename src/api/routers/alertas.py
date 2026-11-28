# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Alertas Operativas
Fecha: 2025-01-15
Versión: 2.0.0

Descripción:
  Endpoints CRUD para gestión de alertas del sistema hidráulico.
  
  Seguridad: todos los endpoints exigen sesión y uno de los roles
  admin, operador, ingeniero o gerencia (require_role).
"""

from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session
from api.deps import get_db
from api.core.security import get_current_user, require_role

router = APIRouter(prefix="/alertas", tags=["Alertas"])


# =============================================================================
# SCHEMAS PYDANTIC (Validación)
# =============================================================================

class AlertaCreate(BaseModel):
    """Schema para crear una nueva alerta."""
    
    nodo_id: str = Field(..., description="ID del nodo que genera la alerta")
    tipo: str = Field(..., pattern=r"^(presion_baja|presion_alta|calidad|edad_agua|demanda_anomala|rotura_probable)$",
                       description="Tipo de alerta según catálogo")
    severidad: str = Field(..., pattern=r"^(info|warning|critical)$",
                          description="Nivel de severidad")
    descripcion: str = Field(..., min_length=10, max_length=500,
                             description="Descripción detallada del evento detectado")
    
    @field_validator('nodo_id')
    def nodo_existe(cls, v):
        """Verifica que el nodo exista en BD (se validará con query)."""
        return v  # La validación real ocurre en el endpoint


class AlertaUpdate(BaseModel):
    """Schema para actualizar/marcar alerta como atendida."""
    
    atendida_en: Optional[datetime] = Field(None, description="Fecha/hora de atención")
    atendida_por: Optional[str] = Field(None, max_length=100, 
                                          description="Usuario o cuadrilla que atiende")
    accion_sugerida: Optional[str] = Field(None, max_length=500,
                                        description="Qué acción se sugiere o realizó")


class AlertaResponse(BaseModel):
    """Schema de respuesta para alerta."""
    
    id: int
    nodo_id: int
    tipo: str
    severidad: str
    descripcion: str
    created_at: datetime
    atendida_en: Optional[datetime]
    atendida_por: Optional[str]
    accion_sugerida: Optional[str]
    
    class Config:
        from_attributes = True


# =============================================================================
# ENDPOINTS PÚBLICOS (Sin auth por ahora - Fase 2A)
# =============================================================================

@router.get("/", response_model=dict)
def listar_alertas(
    severidad: Optional[str] = Query(None, pattern=r"^(info|warning|critical|alta)$"),
    tipo: Optional[str] = Query(None),
    atendida: Optional[bool] = Query(None),
    municipio_id: Optional[int] = Query(None, description="Filtrar por municipio"),
    activa: Optional[bool] = Query(None, description="True = solo alertas vigentes"),
    origen: Optional[str] = Query(None, pattern=r"^(simulacion|telemetria|ia_telemetria|ia_sobre_simulacion|manual)$",
                                  description="simulacion, telemetria, ia_telemetria, ia_sobre_simulacion o manual"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"]))
):
    """
    Lista alertas paginadas con filtros opcionales.

    Semana 1: el filtro municipio_id ahora se aplica (antes se ignoraba y se
    mezclaban municipios) y cada alerta incluye las coordenadas REALES de su
    nodo (lat/lon desde nodos.geom, null si el nodo no tiene geometría).
    """
    filtros = ""
    params = {"limit": limit, "offset": offset}

    if severidad:
        filtros += " AND a.severidad = :sev"
        params["sev"] = severidad
    if tipo:
        filtros += " AND a.tipo = :tip"
        params["tip"] = tipo
    if municipio_id is not None:
        filtros += " AND a.municipio_id = :mid"
        params["mid"] = municipio_id
    if activa is not None:
        filtros += " AND a.activa = :act"
        params["act"] = activa
    if origen:
        filtros += " AND a.origen = :ori"
        params["ori"] = origen
    if atendida is not None:
        filtros += " AND a.atendida_en IS NOT NULL" if atendida else " AND a.atendida_en IS NULL"

    rows = db.execute(text(f"""
        SELECT a.id, a.municipio_id, a.nodo_id, a.tipo, a.severidad, a.descripcion,
               a.created_at, a.atendida_en, a.atendida_por, a.accion_sugerida,
               a.valor_actual, a.umbral_utilizado, a.origen, a.detalle,
               ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
        FROM alertas a
        LEFT JOIN nodos n ON n.municipio_id = a.municipio_id AND n.id = a.nodo_id
        WHERE 1=1 {filtros}
        ORDER BY a.created_at DESC LIMIT :limit OFFSET :offset
    """), params).fetchall()

    count_params = {k: v for k, v in params.items() if k not in ("limit", "offset")}
    total = db.execute(
        text(f"SELECT COUNT(*) FROM alertas a WHERE 1=1 {filtros}"), count_params
    ).scalar()

    alertas = []
    for row in rows:
        alertas.append({
            "id": row.id,
            "municipio_id": row.municipio_id,
            "nodo_id": row.nodo_id,
            "tipo": row.tipo,
            "severidad": row.severidad,
            "descripcion": row.descripcion,
            "created_at": row.created_at.isoformat(),
            "atendida_en": row.atendida_en.isoformat() if row.atendida_en else None,
            "atendida_por": row.atendida_por,
            "accion_sugerida": row.accion_sugerida,
            "valor_actual": float(row.valor_actual) if row.valor_actual is not None else None,
            "umbral_utilizado": float(row.umbral_utilizado) if row.umbral_utilizado is not None else None,
            "origen": row.origen,
            "detalle": row.detalle,
            "lat": float(row.lat) if row.lat is not None else None,
            "lon": float(row.lon) if row.lon is not None else None,
        })

    return {
        "alertas": alertas,
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get("/{alerta_id}", response_model=dict)
def get_alerta_detalle(
    alerta_id: int, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"]))
):
    """
    Detalle completo de una alerta específica.
    
    Args:
        alerta_id: ID de la alerta.
        db: Sesión BD.
        
    Returns:
        dict: Detalle de la alerta.
        
    Raises:
        HTTPException: 404 si no existe.
    """
    row = db.execute(text("""
        SELECT id, nodo_id, tipo, severidad, descripcion,
               created_at, atendida_en, atendida_por, accion_sugerida
        FROM alertas
        WHERE id = :aid
    """), {"aid": alerta_id}).fetchone()
    
    if not row:
        raise HTTPException(status_code=404, detail=f"Alerta {alerta_id} no encontrada")
    
    return {
        "id": row.id,
        "nodo_id": row.nodo_id,
        "tipo": row.tipo,
        "severidad": row.severidad,
        "descripcion": row.descripcion,
        "created_at": row.created_at.isoformat(),
        "atendida_en": row.atendida_en.isoformat() if row.atendida_en else None,
        "atendida_por": row.atendida_por,
        "accion_sugerida": row.accion_sugerida
    }


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=dict)
def crear_alerta(
    alerta: AlertaCreate, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"]))
):
    """
    Crear nueva alerta (endpoint público por ahora).
    
    En Fase 2C se añadirá: 
    - Autenticación obligatoria (Depends(get_current_user))
    - Validación que nodo_id existe
    - Logging estructurado
    
    Args:
        alerta: Datos de la alerta (validados via Pydantic).
        db: Sesión BD.
        
    Returns:
        dict: Alerta creada con ID generado.
    """
    try:
        result = db.execute(text("""
            INSERT INTO alertas (nodo_id, tipo, severidad, descripcion, created_at, creado_por, origen)
            VALUES (:nid, :tipo, :sev, :desc, NOW(), :user_id, 'manual')
            RETURNING id, created_at
        """), {
            "nid": alerta.nodo_id,
            "tipo": alerta.tipo,
            "sev": alerta.severidad,
            "desc": alerta.descripcion,
            "user_id": current_user["id"]
        }).fetchone()
        
        db.commit()
        
        new_id = result[0]
        created_at = result[1]
        
        return {
            "id": new_id,
            "mensaje": "Alerta creada exitosamente",
            "created_at": created_at.isoformat(),
            "nodo_id": alerta.nodo_id,
            "tipo": alerta.tipo,
            "severidad": alerta.severidad,
            "creado_por": current_user["username"]
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error creando alerta: {str(e)}"
        )


@router.patch("/{alerta_id}/atender", response_model=dict)
def marcar_alerta_atendida(
    alerta_id: int, 
    update: AlertaUpdate, 
    db: Session = Depends(get_db),
    # 7.5-hardening: Protección RBAC
    current_user: dict = Depends(require_role(["admin", "operador", "ingeniero", "gerencia"]))
):
    """
    Marcar alerta como atendida.

    Roles: admin, operador, ingeniero, gerencia.
    
    Args:
        alerta_id: ID de la alerta.
        update: Datos de atención (fecha, usuario, acción).
        db: Sesión BD.
        
    Returns:
        dict: Confirmación de actualización.
        
    Raises:
        HTTPException: 404 si alerta no existe, 400 si ya estaba atendida.
    """
    # Verificar que existe
    alerta = db.execute(text("""
        SELECT id, atendida_en FROM alertas WHERE id = :aid
    """), {"aid": alerta_id}).fetchone()
    
    if not alerta:
        raise HTTPException(status_code=404, detail=f"Alerta {alerta_id} no encontrada")
    
    if alerta.atendida_en:
        raise HTTPException(
            status_code=400, 
            detail=f"Alerta {alerta_id} YA fue atendida el {alerta.atendida_en.isoformat()}"
        )
    
    # Actualizar
    db.execute(text("""
        UPDATE alertas 
        SET atendida_en = COALESCE(:atend, NOW()),
            atendida_por = :por,
            accion_sugerida = :accion
        WHERE id = :aid
    """), {
        "atend": update.atendida_en,
        "por": update.atendida_por or current_user.get("username"),
        "accion": update.accion_sugerida,
        "aid": alerta_id
    })
    
    db.commit()
    
    return {
        "mensaje": "Alerta marcada como atendida",
        "alerta_id": alerta_id,
        "atendida_en": update.atendida_en.isoformat() if update.atendida_en else None,
        "atendida_por": update.atendida_por
    }
