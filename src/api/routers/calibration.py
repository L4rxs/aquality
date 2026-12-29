# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
REST router of the automatic calibration pipeline (Phase 3A).

POST /api/v1/calibrations/upload          → receives the billing CSV and starts the pipeline
GET  /api/v1/calibrations/history       → lists earlier calibrations (paginated)
GET  /api/v1/calibrations/history/{id}  → full detail of a calibration
POST /api/v1/calibrations/{id}/roughness → calibrates the roughness on that demand calibration (E1c)
GET  /api/v1/calibrations/{id}/groups   → groups and errors of a roughness calibration (E1c)

Required CSV format (UTF-8, comma separated):
    conexion_id, period_month, period_year, consumo_m3 [, latitud, longitud]

Allowed roles: upload → admin, ingeniero; historial and detail → admin, gerencia, ingeniero.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.core import access_log
from api.core.errors import DomainError
from api.core.security import require_role
from api.core.stored_json import to_api
from api.deps import get_db
from api.schemas.calibration import ApproveRequest, RoughnessGroups, RoughnessRequested
from api.services import calibration as svc
from api.services.analytics import roughness_runs

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/calibrations", tags=["Calibración"])

READ_ROLES = ["admin", "gerencia", "ingeniero"]


@router.post(
    "/upload",
    response_class=JSONResponse,
    status_code=201,
    summary="Upload CSV de facturación e inicio de pipeline de calibración",
    response_description="CSV recibido y tarea de calibración iniciada en background",
)
async def upload_billing_csv(
    file: UploadFile = File(..., description="Archivo CSV UTF-8, separador coma"),
    network_code: str | None = Query(
        default=None,
        description="Código de la red (ej: cerete); obligatorio si no llega network_id",
        min_length=2,
        max_length=50,
    ),
    network_id: int | None = Query(default=None, ge=1, description="Red (F6); si llega, manda sobre network_code"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> JSONResponse:
    """
    Recibe CSV de facturación, valida estructura y lanza pipeline de calibración
    en Celery de forma asíncrona.

    ⚠️ v7.5: Endpoint migrado a asíncrono. Use GET /tasks/{task_id} para polling.

    **Formato CSV requerido** (UTF-8, separador coma, punto decimal):
    ```
    conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud
    CRT-0001-A.3,1,2025,18.40,8.8902,-75.8123
    ```

    **Columnas obligatorias:** `conexion_id`, `periodo_mes`, `periodo_ano`, `consumo_m3`

    **Columnas opcionales:** `latitud`, `longitud` (si faltan, asignación espacial omitida)

    **Roles requeridos:** `admin`, `ingeniero`
    """
    csv = svc.validate_csv(file.filename, await file.read())
    enqueued = svc.enqueue_pipeline(db, csv, network_id, network_code, current_user)
    task_id = enqueued["task_id"]
    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "message": "CSV recibido. Pipeline de calibración iniciado en background.",
            "file": file.filename,
            "records": csv.valid_rows,
            "discarded_rows": csv.original_rows - csv.valid_rows,
            "network": enqueued["code"],
            "task_id": task_id,
            "status_url": f"/api/v1/tasks/{task_id}",
            "estimated_seconds": 600,
            "next_step": f"Consultar estado en /api/v1/tasks/{task_id}",
            "note": "La calibración tarda ~5-10 minutos dependiendo del tamaño del CSV",
        },
    )


@router.get("/history", summary="Historial de calibraciones de una red", response_model=None)
def get_history(
    network_code: str | None = Query(default=None, min_length=2, max_length=50),
    network_id: int | None = Query(default=None, ge=1, description="Red (F6); si llega, manda sobre network_code"),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """
    Calibraciones de la red, la más reciente primero, con MAE antes y después,
    estado, quién la ejecutó y quién la aprobó.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    response = svc.history(db, network_id, network_code, limit)
    logger.info(
        "Historial calibraciones consultado: red=%s registros=%d usuario=%s",
        response["network"],
        response["total"],
        current_user.get("username"),
    )
    return response


@router.get(
    "/history/{calibration_id}",
    summary="Detalle de una calibración: candidato frente al modelo activo",
    response_model=None,
)
def calibration_detail(
    calibration_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """
    Comparación del candidato con el modelo activo (F6): MAE antes y después,
    factores aplicados y limitados, todos los nodos ajustados con su ubicación
    (para el mapa) y si se puede aprobar.

    - `is_obsolete`: el modelo activo cambió después de generar el candidato (no se
      puede aprobar; hay que recalibrar).
    - `requires_phrase`: candidato sin validación de campo; para aprobarlo hay
      que escribir `confirmation_phrase`.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    detail = svc.detail(db, calibration_id)
    logger.info("Detalle calibración consultado: id=%d usuario=%s", calibration_id, current_user.get("username"))
    return detail


@router.get("/versions", summary="Versiones del modelo activo de una red", response_model=None)
def model_versions(
    network_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """
    Modelo activo (SHA-256 y fecha del archivo) y cada aprobación que lo
    reemplazó, con quién aprobó, cuándo, con qué validación y el respaldo del
    modelo anterior. Hasta F11 (tabla `model_versions`) la historia sale de
    `calibrations` aprobadas: una carga manual del `.inp` no aparece aquí.
    """
    return svc.versions(db, network_id)


@router.post(
    "/{calibration_id}/roughness",
    status_code=202,
    response_model=RoughnessRequested,
    summary="Calibrar la rugosidad sobre una calibración de demanda",
)
def calibrate_roughness(
    calibration_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """
    Crea otra calibración que ajusta la rugosidad por grupos de tuberías a partir de una de demanda terminada.

    El modelo activo no cambia: queda un candidato que se aprueba igual que los demás, y solo si mejora en las
    mediciones que no se usaron para ajustar.

    - 404 si la calibración no existe.
    - 409 si no es de demanda, no terminó, no dejó candidato o el modelo activo cambió desde entonces; también
      si la red ya tiene una de rugosidad en curso.

    **Roles:** `admin`, `ingeniero`
    """
    return roughness_runs.request_run(db, calibration_id, current_user["id"])


@router.get(
    "/{calibration_id}/groups",
    response_model=RoughnessGroups,
    summary="Grupos de una calibración de rugosidad",
)
def roughness_groups(
    calibration_id: int,
    db: Session = Depends(get_db),
    _user: dict = Depends(require_role(READ_ROLES)),
) -> dict[str, Any]:
    """
    Factor de cada grupo de tuberías y error del modelo activo, del candidato de demanda y del de rugosidad, en
    las mediciones de ajuste y en las reservadas. Se muestra igual cuando el candidato no mejora.

    **Roles:** `admin`, `gerencia`, `ingeniero`
    """
    return roughness_runs.groups_of(db, calibration_id)


@router.post(
    "/{calibration_id}/approve",
    summary="Aprobar un candidato calibrado y promoverlo a modelo activo",
    response_model=None,
)
def approve_calibration_endpoint(
    calibration_id: int,
    body: ApproveRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """
    Respalda `red_activa.inp` y lo reemplaza por el candidato de la calibración.

    - 404 si no existe; 409 si el estado no es aprobable, el candidato no existe
      o el modelo activo cambió después de generarlo (candidato obsoleto).
    - 422 si falta la contraseña, o si es 'calibrado_solo_facturacion' y no se confirma explícitamente.
    - 403 si la contraseña no coincide; 429 al quinto fallo en 15 minutos. La sesión sigue abierta.

    **Roles:** `admin`, `ingeniero`
    """
    confirm, text_value = body.confirm_without_validation, body.confirmation_text
    try:
        result = svc.approve(db, calibration_id, current_user, confirm, text_value, body.password)
    except DomainError as e:
        db.rollback()
        access_log.register(
            access_log.CALIBRATION_APPROVED,
            request=request,
            user=current_user,
            success=False,
            detail={"calibracion_id": calibration_id, "estado_http": e.status, "motivo": e.detail},
        )
        raise
    access_log.register(
        access_log.CALIBRATION_APPROVED,
        request=request,
        user=current_user,
        detail={
            "calibracion_id": calibration_id,
            "confirmar_sin_validacion": confirm,
            "confirmacion_texto": text_value,
            "estado_previo": result.get("estado_previo"),
            "modelo_sha256": result.get("modelo_sha256"),
        },
    )
    return to_api(result)
