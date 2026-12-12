# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fase 4A: Módulo de Escenarios Hidráulicos What-If
Endpoints para crear, listar, simular y eliminar escenarios hipotéticos.

Un escenario permite preguntar "¿qué pasa si..." al modelo hidráulico:
- Cerrar una válvula
- Cambiar diámetro de tubería
- Aumentar demanda en un sector
- Quitar una bomba

Endpoints:
    POST   /api/v1/escenarios              → Crear escenario (borrador)
    GET    /api/v1/escenarios              → Listar escenarios
    GET    /api/v1/escenarios/{id}         → Detalle con modificaciones y resultados
    POST   /api/v1/escenarios/{id}/simular → Disparar simulación comparativa
    DELETE /api/v1/escenarios/{id}         → Eliminar escenario (solo admin)

Roles:
    - Crear/Simular: admin, ingeniero
    - Listar/Detalle: admin, gerencia, ingeniero
    - Eliminar: admin

Fecha: 2026-05
Versión: 1.0.0
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.escenarios import CierreRequest, EscenarioCreate
from api.services import escenarios as svc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/escenarios", tags=["Escenarios"])

# Compatibilidad: la lista blanca vive en el servicio
TIPOS_VALIDOS = svc.TIPOS_VALIDOS


@router.post(
    "/",
    response_class=JSONResponse,
    status_code=201,
    summary="Crear escenario hipotético what-if",
    response_description="Escenario creado en estado 'borrador'",
)
def crear_escenario(
    data: EscenarioCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> JSONResponse:
    """
    Crear un nuevo escenario hipotético.

    El escenario se crea en estado **borrador**. Para simularlo,
    llamar `POST /api/v1/escenarios/{id}/simular`.

    **Tipos de modificación soportados (8):**
    - `cerrar_valvula`: Cerrar una válvula — `{}`
    - `abrir_valvula`: Abrir una válvula — `{}`
    - `cambiar_diametro`: Cambiar diámetro tubería — `{diametro_mm: 300}`
    - `cambiar_rugosidad`: Cambiar rugosidad — `{rugosidad: 100}`
    - `agregar_demanda`: Agregar consumo a nodo — `{demanda_ls: 5.0}`
    - `quitar_demanda`: Poner demanda en 0 — `{}`
    - `cambiar_elevacion`: Cambiar elevación nodo — `{elevacion_m: 45.0}`
    - `cerrar_bomba`: Apagar una bomba — `{}`

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return JSONResponse(status_code=201, content=svc.crear(db, data, current_user))


@router.get("/", summary="Listar escenarios existentes", response_model=None)
def listar_escenarios(
    red_codigo: str = Query(default="cerete", min_length=2, max_length=50),
    estado: str | None = Query(default=None, description="Filtrar: borrador, simulando, completado, error"),
    limite: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> list[dict[str, Any]]:
    """
    Listar escenarios existentes para una red.

    **Filtros opcionales:**
    - `estado`: 'borrador', 'simulando', 'completado', 'error'
    - `red_codigo`: código de la red (default: cerete)

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    escenarios = svc.listar(db, red_codigo, estado, limite)
    logger.info(
        "Escenarios listados: red=%s total=%d usuario=%s",
        red_codigo,
        len(escenarios),
        current_user.get("username"),
    )
    return escenarios


@router.get("/{escenario_id}", summary="Detalle completo de un escenario", response_model=None)
def obtener_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> dict[str, Any]:
    """
    Detalle completo de un escenario: modificaciones, resultados (si simulado)
    y resumen estadístico con semáforo de colores.

    **Semáforo de delta presión:**
    - 🟢 `delta > 0` → Mejora presión
    - 🟡 `-5 < delta ≤ 0` → Leve degradación
    - 🔴 `delta ≤ -5` → Caída crítica

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    detalle = svc.detalle(db, escenario_id)
    logger.info(
        "Detalle escenario consultado: id=%d estado=%s usuario=%s",
        escenario_id,
        detalle["estado"],
        current_user.get("username"),
    )
    return detalle


# F4: Analizar un cierre (/watermain) — todo en el backend con WNTR


@router.get(
    "/cierre/tuberias", summary="Tuberías de una red para analizar un cierre (todas, sin límite)", response_model=None
)
def tuberias_para_cierre(
    red_id: int = Query(..., ge=1),
    geometria: bool = Query(False, description="Incluir la geometría (por defecto no: el mapa usa teselas)"),
    ids: str | None = Query(None, max_length=20_000, description="Solo estas tuberías, separadas por comas"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador", "gerencia"])),
) -> dict[str, Any]:
    """
    Todas las tuberías activas de la red para el selector de /watermain. Sin
    límite de filas: el selector de antes pedía `/red/tuberias` con `limit=1000`
    y en v9 (1583 tuberías) faltaban tramos.

    F24b: sin geometría por defecto; el mapa dibuja la red con teselas. Con
    `geometria=true&ids=a,b` trae la geometría de esas tuberías (la elegida y
    las que el cierre aísla), no la de toda la red.
    """
    lista = [i.strip() for i in ids.split(",") if i.strip()][:2000] if ids else None
    return svc.tuberias_para_cierre(db, red_id, geometria=geometria, ids=lista)


@router.post(
    "/cierre",
    status_code=202,
    summary="Analizar el cierre de una tubería (asíncrono)",
    response_description="Tarea encolada en simulacion_interactiva; sondear GET /tareas/{task_id}",
    response_model=None,
)
def analizar_cierre(
    data: CierreRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador"])),
) -> dict[str, Any]:
    """
    Encola el análisis de cierre sobre el modelo activo **completo** de la red:
    busca las válvulas de aislamiento en la topología real (networkx), simula
    la red base y con el cierre (WNTR) y devuelve, en el resultado de la
    tarea, todos los nodos con su presión base, su presión con el cierre y su
    Δ, además de qué se cerró en realidad. Si el modelo no tiene válvulas que
    aíslen el tramo, el resultado lo dice y se cierra solo la tubería.
    """
    return svc.encolar_cierre(db, data.red_id, data.tuberia_id, current_user)


@router.post(
    "/{escenario_id}/simular",
    status_code=202,
    summary="Disparar simulación comparativa what-if",
    response_description="Simulación encolada en background",
)
def simular_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> JSONResponse:
    """
    Disparar simulación del escenario en background (Celery). Sondear
    `GET /tareas/{task_id}`. El worker copia el modelo activo, aplica las
    modificaciones, simula ambos modelos con WNTR y guarda el Δ de presión
    por nodo y hora con su semáforo.

    **Solo funciona si el escenario está en estado 'borrador' o 'error'.**

    **Roles requeridos:** `admin`, `ingeniero`
    """
    task_id = svc.encolar_simulacion(db, escenario_id, current_user)
    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "mensaje": "Simulación iniciada en background",
            "escenario_id": escenario_id,
            "estado": "simulando",
            "task_id": task_id,
            "status_url": f"/api/v1/tareas/{task_id}",
            "estimated_seconds": 900,
            "proximo_paso": f"Consultar GET /api/v1/tareas/{task_id} en ~2-5 minutos",
        },
    )


@router.delete(
    "/{escenario_id}",
    status_code=204,
    summary="Eliminar escenario y datos asociados",
    response_description="Escenario eliminado",
)
def eliminar_escenario(
    escenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> None:
    """
    Eliminar un escenario y todos sus datos asociados (ON DELETE CASCADE).

    **No se puede eliminar un escenario en estado 'simulando'.**

    **Roles requeridos:** `admin`
    """
    svc.eliminar(db, escenario_id, current_user)
