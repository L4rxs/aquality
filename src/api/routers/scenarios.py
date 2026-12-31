# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
What-if hydraulic scenarios (Phase 4A): create, list, simulate and delete them.

A scenario asks the hydraulic model "what happens if…": close a valve, change the diameter
of a pipe, raise the demand of a sector or remove a pump.

Endpoints:
    POST   /api/v1/scenarios              → create a scenario (draft)
    GET    /api/v1/scenarios              → list the scenarios
    GET    /api/v1/scenarios/{id}         → detail with changes and results
    POST   /api/v1/scenarios/{id}/simulate → start the comparative simulation
    DELETE /api/v1/scenarios/{id}         → delete the scenario (admin only)

Roles:
    - Create/simulate: admin, ingeniero
    - List/detail: admin, gerencia, ingeniero
    - Delete: admin
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.core.security import require_role
from api.deps import get_db
from api.schemas.scenarios import ScenarioCreate, ShutdownRequest
from api.schemas.tool_endpoint_contracts import ShutdownEnqueuedOut
from api.services import scenarios as svc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scenarios", tags=["Escenarios"])

# Compatibility: the allow list lives in the service
VALID_TYPES = svc.VALID_TYPES


@router.post(
    "/",
    response_class=JSONResponse,
    status_code=201,
    summary="Crear escenario hipotético what-if",
    response_description="Escenario creado en estado 'borrador'",
)
def create_scenario(
    data: ScenarioCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> JSONResponse:
    """
    Crear un nuevo escenario hipotético.

    El escenario se crea en estado **borrador**. Para simularlo,
    llamar `POST /api/v1/scenarios/{id}/simulate`.

    **Tipos de modificación soportados (8):**
    - `cerrar_valvula`: Cerrar una válvula — `{}`
    - `abrir_valvula`: Abrir una válvula — `{}`
    - `cambiar_diametro`: Cambiar diámetro tubería — `{diameter_mm: 300}`
    - `cambiar_rugosidad`: Cambiar rugosidad — `{roughness: 100}`
    - `agregar_demanda`: Agregar consumo a nodo — `{demand_ls: 5.0}`
    - `quitar_demanda`: Poner demanda en 0 — `{}`
    - `cambiar_elevacion`: Cambiar elevación nodo — `{elevation_m: 45.0}`
    - `cerrar_bomba`: Apagar una bomba — `{}`

    **Roles requeridos:** `admin`, `ingeniero`
    """
    return JSONResponse(status_code=201, content=svc.create(db, data, current_user))


@router.get("/", summary="Listar escenarios existentes", response_model=None)
def list_scenarios(
    network_code: str = Query(..., min_length=2, max_length=50),
    status: str | None = Query(default=None, description="Filtrar: borrador, simulando, completado, error"),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
) -> list[dict[str, Any]]:
    """
    Listar escenarios existentes para una red.

    **Filtros opcionales:**
    - `status`: 'borrador', 'simulando', 'completado', 'error'
    - `network_code`: código de la red (obligatorio)

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    scenarios = svc.list_items(db, network_code, status, limit)
    logger.info(
        "Escenarios listados: red=%s total=%d usuario=%s",
        network_code,
        len(scenarios),
        current_user.get("username"),
    )
    return scenarios


@router.get("/{scenario_id}", summary="Detalle completo de un escenario", response_model=None)
def get_scenario(
    scenario_id: int,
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
    detail = svc.detail(db, scenario_id)
    logger.info(
        "Detalle escenario consultado: id=%d estado=%s usuario=%s",
        scenario_id,
        detail["status"],
        current_user.get("username"),
    )
    return detail


# F4: analyse a shutdown (/watermain) — all of it in the backend with WNTR


@router.get(
    "/shutdown/pipes", summary="Tuberías de una red para analizar un cierre (todas, sin límite)", response_model=None
)
def pipes_for_shutdown(
    network_id: int = Query(..., ge=1),
    geometry: bool = Query(False, description="Incluir la geometría (por defecto no: el mapa usa teselas)"),
    ids: str | None = Query(None, max_length=20_000, description="Solo estas tuberías, separadas por comas"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador", "gerencia"])),
) -> dict[str, Any]:
    """
    Todas las tuberías activas de la red para el selector de /watermain. Sin
    límite de filas: el selector de antes pedía `/network-elements/pipes` con `limit=1000`
    y en v9 (1583 tuberías) faltaban tramos.

    F24b: sin geometría por defecto; el mapa dibuja la red con teselas. Con
    `geometry=true&ids=a,b` trae la geometría de esas tuberías (la elegida y
    las que el cierre aísla), no la de toda la red.
    """
    items = [i.strip() for i in ids.split(",") if i.strip()][:2000] if ids else None
    return svc.pipes_for_shutdown(db, network_id, geometry=geometry, ids=items)


@router.post(
    "/shutdown",
    status_code=202,
    summary="Analizar el cierre de una tubería (asíncrono)",
    response_description="Tarea encolada en simulation_interactive; sondear GET /tasks/{task_id}",
    response_model=ShutdownEnqueuedOut,
)
def analyze_shutdown(
    data: ShutdownRequest,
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
    return svc.enqueue_shutdown(db, data.network_id, data.pipe_id, current_user)


@router.post(
    "/{scenario_id}/simulate",
    status_code=202,
    summary="Disparar simulación comparativa what-if",
    response_description="Simulación encolada en background",
)
def simulate_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> JSONResponse:
    """
    Disparar simulación del escenario en background (Celery). Sondear
    `GET /tasks/{task_id}`. El worker copia el modelo activo, aplica las
    modificaciones, simula ambos modelos con WNTR y guarda el Δ de presión
    por nodo y hora con su semáforo.

    **Solo funciona si el escenario está en estado 'borrador' o 'error'.**

    **Roles requeridos:** `admin`, `ingeniero`
    """
    task_id = svc.enqueue_simulation(db, scenario_id, current_user)
    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "message": "Simulación iniciada en background",
            "scenario_id": scenario_id,
            "status": "simulando",
            "task_id": task_id,
            "status_url": f"/api/v1/tasks/{task_id}",
            "estimated_seconds": 900,
            "next_step": f"Consultar GET /api/v1/tasks/{task_id} en ~2-5 minutos",
        },
    )


@router.delete(
    "/{scenario_id}",
    status_code=204,
    summary="Eliminar escenario y datos asociados",
    response_description="Escenario eliminado",
)
def delete_scenario(
    scenario_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> None:
    """
    Eliminar un escenario y todos sus datos asociados (ON DELETE CASCADE).

    **No se puede eliminar un escenario en estado 'simulando'.**

    **Roles requeridos:** `admin`
    """
    svc.remove(db, scenario_id, current_user)
