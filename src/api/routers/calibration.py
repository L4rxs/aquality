# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: Calibración Automática - Router REST (Fase 3A)
Fecha: 2026-04-28
Versión: 1.0.0

Descripción:
  Endpoints REST para el pipeline de calibración automática.

  Endpoints:
    POST /api/v1/calibracion/upload    → Recibe CSV de facturación y lanza pipeline
    GET  /api/v1/calibracion/historial → Lista calibraciones anteriores (paginado)
    GET  /api/v1/calibracion/historial/{id} → Detalle completo de una calibración

  Formato CSV requerido (UTF-8, separador coma):
    conexion_id, periodo_mes, periodo_ano, consumo_m3 [, latitud, longitud]

  Roles permitidos:
    - upload:   admin, ingeniero
    - historial/detalle: admin, gerencia, ingeniero

  Test rápido:
    TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \\
      -d "username=admin&password=CambiaEstaContrasena2025!" | jq -r '.access_token')

    curl -X POST http://localhost:8000/api/v1/calibracion/upload \\
      -H "Authorization: Bearer $TOKEN" \\
      -F "file=@test_facturacion.csv" \\
      -F "municipio_codigo=cerete"
    # Esperado: 201 Created

    curl http://localhost:8000/api/v1/calibracion/historial \\
      -H "Authorization: Bearer $TOKEN" | jq
    # Esperado: {"municipio": "cerete", "total": 0, "calibraciones": []}
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.security import require_role
from api.deps import get_db
from api.schemas.calibracion import AprobarRequest
from api.services import calibracion as svc

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/calibracion", tags=["Calibración"])

ROLES_LECTURA = ["admin", "gerencia", "ingeniero"]


@router.post(
    "/upload",
    response_class=JSONResponse,
    status_code=201,
    summary="Upload CSV de facturación e inicio de pipeline de calibración",
    response_description="CSV recibido y tarea de calibración iniciada en background",
)
async def upload_csv_facturacion(
    file: UploadFile = File(..., description="Archivo CSV UTF-8, separador coma"),
    municipio_codigo: str = Query(
        default="cerete",
        description="Código del municipio (ej: cerete)",
        min_length=2,
        max_length=50,
    ),
    red_id: int | None = Query(default=None, ge=1, description="Red (F6); si llega, manda sobre municipio_codigo"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> JSONResponse:
    """
    Recibe CSV de facturación, valida estructura y lanza pipeline de calibración
    en Celery de forma asíncrona.

    ⚠️ v7.5: Endpoint migrado a asíncrono. Use GET /tareas/{task_id} para polling.

    **Formato CSV requerido** (UTF-8, separador coma, punto decimal):
    ```
    conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud
    CRT-0001-A.3,1,2025,18.40,8.8902,-75.8123
    ```

    **Columnas obligatorias:** `conexion_id`, `periodo_mes`, `periodo_ano`, `consumo_m3`

    **Columnas opcionales:** `latitud`, `longitud` (si faltan, asignación espacial omitida)

    **Roles requeridos:** `admin`, `ingeniero`
    """
    csv = svc.validar_csv(file.filename, await file.read())
    encolado = svc.encolar_pipeline(db, csv, red_id, municipio_codigo, current_user)
    task_id = encolado["task_id"]
    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "mensaje": "CSV recibido. Pipeline de calibración iniciado en background.",
            "archivo": file.filename,
            "registros": csv.filas_validas,
            "filas_descartadas": csv.filas_originales - csv.filas_validas,
            "municipio": encolado["codigo"],
            "task_id": task_id,
            "status_url": f"/api/v1/tareas/{task_id}",
            "estimated_seconds": 600,
            "proximo_paso": f"Consultar estado en /api/v1/tareas/{task_id}",
            "nota": "La calibración tarda ~5-10 minutos dependiendo del tamaño del CSV",
        },
    )


@router.get("/historial", summary="Historial de calibraciones de una red", response_model=None)
def obtener_historial(
    municipio_codigo: str = Query(default="cerete", min_length=2, max_length=50),
    red_id: int | None = Query(default=None, ge=1, description="Red (F6); si llega, manda sobre municipio_codigo"),
    limite: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """
    Calibraciones de la red, la más reciente primero, con MAE antes y después,
    estado, quién la ejecutó y quién la aprobó.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    respuesta = svc.historial(db, red_id, municipio_codigo, limite)
    logger.info(
        "Historial calibraciones consultado: red=%s registros=%d usuario=%s",
        respuesta["municipio"],
        respuesta["total"],
        current_user.get("username"),
    )
    return respuesta


@router.get(
    "/historial/{calibracion_id}",
    summary="Detalle de una calibración: candidato frente al modelo activo",
    response_model=None,
)
def detalle_calibracion(
    calibracion_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """
    Comparación del candidato con el modelo activo (F6): MAE antes y después,
    factores aplicados y limitados, todos los nodos ajustados con su ubicación
    (para el mapa) y si se puede aprobar.

    - `obsoleto`: el modelo activo cambió después de generar el candidato (no se
      puede aprobar; hay que recalibrar).
    - `requiere_frase`: candidato sin validación de campo; para aprobarlo hay
      que escribir `frase_confirmacion`.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    detalle = svc.detalle(db, calibracion_id)
    logger.info("Detalle calibración consultado: id=%d usuario=%s", calibracion_id, current_user.get("username"))
    return detalle


@router.get("/versiones", summary="Versiones del modelo activo de una red", response_model=None)
def versiones_modelo(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
) -> dict[str, Any]:
    """
    Modelo activo (SHA-256 y fecha del archivo) y cada aprobación que lo
    reemplazó, con quién aprobó, cuándo, con qué validación y el respaldo del
    modelo anterior. Hasta F11 (tabla `modelos_version`) la historia sale de
    `calibraciones` aprobadas: una carga manual del `.inp` no aparece aquí.
    """
    return svc.versiones(db, red_id)


@router.post(
    "/{calibracion_id}/aprobar",
    summary="Aprobar un candidato calibrado y promoverlo a modelo activo",
    response_model=None,
)
def aprobar_calibracion_endpoint(
    calibracion_id: int,
    request: Request,
    body: AprobarRequest | None = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
) -> dict[str, Any]:
    """
    Respalda `red_activa.inp` y lo reemplaza por el candidato de la calibración.

    - 404 si no existe; 409 si el estado no es aprobable, el candidato no existe
      o el modelo activo cambió después de generarlo (candidato obsoleto).
    - 422 si es 'calibrado_solo_facturacion' y no se confirma explícitamente.

    **Roles:** `admin`, `ingeniero`
    """
    confirmar = bool(body and body.confirmar_sin_validacion)
    texto = body.confirmacion_texto if body else None
    resultado = svc.aprobar(db, calibracion_id, current_user, confirmar, texto)
    bitacora.registrar(
        bitacora.CALIBRACION_APROBADA,
        request=request,
        usuario=current_user,
        detalle={
            "calibracion_id": calibracion_id,
            "confirmar_sin_validacion": confirmar,
            "confirmacion_texto": texto,
            "estado_previo": resultado.get("estado_previo"),
            "modelo_sha256": resultado.get("modelo_sha256"),
        },
    )
    return resultado
