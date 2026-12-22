# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Red Hidráulica (Nodos y Tuberías)

Endpoints de consulta de la red hidráulica en GeoJSON (RFC 7946, EPSG:4326)
para los mapas. Todos exigen sesión y rol (F2). Las consultas viven en
``api.services.red_hidraulica`` (F10a); este router solo valida y responde.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.services import red_hidraulica as svc
from api.services.estado_presion import estado_presion_red
from api.services.normativo import ServicioNormativo

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/red", tags=["Red Hidráulica"])

ROLES_LECTURA = ["admin", "operador", "ingeniero", "gerencia"]


@router.get("/nodos", response_model=dict)
def get_nodos(
    red_id: int | None = Query(None, description="Filtrar por red ID"),
    niveles: str | None = Query(None, description="Filtrar por nivel de confianza, separado por comas (0,1,2,3)"),
    limit: int = Query(100, ge=1, le=svc.PAGINA_MAXIMA),
    offset: int = Query(0, ge=0),
    despues_de: str | None = Query(None, description="Cursor: id del último nodo de la página anterior"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """
    Nodos activos en GeoJSON, con su **confianza hidráulica** (Semana 2).

    Paginado (F25): sin límite total; cada página trae hasta ``limit`` y
    ``siguiente`` es el cursor de la próxima (``null`` en la última).

    - `nivel` 0–3 y `nivel_confianza` (topologia, simulado,
      calibrado_facturacion, validado_campo). `confianza_calculada=false` si
      aún no se evaluó (se informa como N0, sin evidencia evaluada).
    - `presion_min_estimada` / `presion_max_estimada`: banda Monte Carlo
      p05–p95 en `hora_referencia` (supuestos en GET /red/confianza/resumen).
    - `ultima_validacion` y `delta_mca` de la última medición de campo.
    """
    return svc.nodos(db, red_id, niveles, limit, offset, despues_de)


@router.get("/confianza/resumen", response_model=dict)
def get_resumen_confianza(
    red_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """Conteo y % de nodos por nivel N0–N3 y supuestos de la banda de incertidumbre."""
    from api.services.confianza import resumen_niveles

    svc.exigir_red(db, red_id, "Red hidráulica no encontrada")
    return resumen_niveles(db, red_id)


@router.post("/confianza/recalcular", status_code=202, response_model=dict)
def post_recalcular_confianza(
    red_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """Niveles inmediatos (SQL) y banda Monte Carlo encolada en simulacion_batch."""
    from api.services.confianza import recalcular_niveles
    from core.tareas import encolar

    svc.exigir_red(db, red_id, "Red hidráulica no encontrada")
    conteo = recalcular_niveles(db, red_id)
    # S0 (P1-02): registrada en tareas_async, para que GET /tareas/{banda_task_id} informe su avance
    task_id = encolar(
        db,
        "api.tasks.confianza_tasks.recalcular_confianza_task",
        tipo="confianza",
        referencia_id=red_id,
        red_id=red_id,
        args=[red_id],
    )
    return {"red_id": red_id, "conteo": conteo, "banda_task_id": task_id}


@router.get("/umbrales-presion", response_model=dict)
def umbrales_presion(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """
    Umbrales de presión de la red, de `auditoria_reglas` (F5): mínima del Art. 61
    según la población y máxima estática del Art. 62. El mapa los usa para
    colorear los nodos; sin regla (`valor` null) no se marca ninguno.

    F6: también los de validación de campo (`validacion`: |medido − simulado|
    que se marca ▲ y ■ en /campo y en la capa de confianza).
    """
    svc.exigir_red(db, red_id)
    normativo = ServicioNormativo(db)
    return {"red_id": red_id, **normativo.umbrales_presion_red(red_id), "validacion": normativo.umbrales_validacion()}


@router.get("/estado-presion", response_model=dict)
def estado_presion(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """
    Estado de presión de la red según la última simulación (paso 0 de F9): las
    alertas agrupadas vigentes de F5 con su conteo y sus nodos, y los umbrales
    de `auditoria_reglas`. Es la única fuente del panel de `/mapa`, del contador de
    la barra superior y de los ■/▲ de presión en el mapa.
    """
    svc.exigir_red(db, red_id)
    return estado_presion_red(db, red_id)


@router.get("/nodos/{nodo_id}/serie", response_model=dict)
def get_serie_nodo(
    nodo_id: str,
    red_id: int = Query(..., description="Red (los IDs de nodo se repiten entre redes)"),
    horas: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """
    Serie horaria REAL de presión y demanda simuladas del nodo (resultados_simulacion),
    últimas `horas` horas hasta la simulación más reciente. Lista vacía si no hay
    simulaciones; nunca se rellenan huecos con valores estimados.
    """
    return svc.serie_nodo(db, red_id, nodo_id, horas)


@router.get("/nodos/{nodo_id}", response_model=dict)
def get_nodo_detalle(
    nodo_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """Detalle de un nodo activo con su última presión simulada (404 si no existe o está inactivo)."""
    return svc.nodo(db, nodo_id)


@router.get("/tuberias", response_model=dict)
def get_tuberias(
    red_id: int | None = Query(None),
    material: str | None = Query(None, description="Filtrar por material (PVC, Hierro, etc.)"),
    tipo: str | None = Query(
        None,
        description="Filtrar por tipo de enlace, separado por comas: pipe, valve, pump",
    ),
    limit: int = Query(100, ge=1, le=svc.PAGINA_MAXIMA),
    despues_de: str | None = Query(None, description="Cursor: id del último enlace de la página anterior"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """
    Enlaces de la red en GeoJSON (LineString), con filtros por red, material y
    tipo. Paginado por cursor (F25): ``siguiente`` es el id para pedir la
    próxima página. `estado_inicial` de válvulas y bombas es el real del `.inp` activo
    (leído con WNTR); la base no lo guarda y nunca se inventa.
    """
    return svc.tuberias(db, red_id, material, tipo, limit, despues_de)


@router.get("/estadisticas", response_model=None)
def get_estadisticas_red(
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """Resumen estadístico de la red hidráulica completa (contadores, sin GeoJSON)."""
    return svc.estadisticas(db)


@router.get("/{red_id}/export-inp")
def export_inp(
    red_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> FileResponse:
    """
    Descarga el modelo .inp activo de la red (copia de lectura; el frontend ya no
    simula: desde F4 el cálculo hidráulico vive solo en el backend).
    """
    ruta, sha = svc.modelo_para_descarga(db, red_id)
    return FileResponse(str(ruta), headers={"X-Content-SHA256": sha}, media_type="text/plain")
