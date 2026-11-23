"""
Módulo: Calibración Automática - Router REST (Fase 3A)
Autor: BlueMetrics Agent [Fase 3A - Calibracion Router]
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

import io
import logging
import os
import uuid
from datetime import datetime
from typing import Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.deps import get_db
from api.core import bitacora
from api.core.security import get_current_user, require_role

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Router principal
# ---------------------------------------------------------------------------

router = APIRouter(
    prefix="/calibracion",
    tags=["Calibración"],
)

# ---------------------------------------------------------------------------
# Columnas obligatorias del CSV (Fase 3 Persona §2)
# ---------------------------------------------------------------------------
COLUMNAS_OBLIGATORIAS = ["conexion_id", "periodo_mes", "periodo_ano", "consumo_m3"]

# ---------------------------------------------------------------------------
# Schemas Pydantic (documentación y tipado de respuestas)
# ---------------------------------------------------------------------------


class UploadResponse(BaseModel):
    """Respuesta al recibir CSV de facturación."""

    mensaje: str
    archivo: str
    registros: int
    municipio: str
    proximo_paso: str
    nota: str


class CalibracionResumen(BaseModel):
    """Item en el historial de calibraciones."""

    id: int
    municipio_id: int
    periodo: str  # "MM/AAAA"
    nodos_ajustados: Optional[int] = None
    mae_antes: Optional[float] = None
    mae_despues: Optional[float] = None
    mejora_mae: Optional[str] = None
    estado: str  # "exitoso" | "sospechoso" | "en_proceso"
    ejecutado_por: Optional[int] = None
    fecha: Optional[str] = None


# ---------------------------------------------------------------------------
# POST /upload
# ---------------------------------------------------------------------------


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
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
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
    # ------------------------------------------------------------------
    # 1. Validar extensión del archivo
    # ------------------------------------------------------------------
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "Solo se aceptan archivos con extensión .csv",
                "error_code": "CALIBRATION_CSV_INVALID_EXT",
                "sugerencia": "Asegúrate de subir un archivo .csv (no .xlsx, .txt, etc.)",
            },
        )

    # ------------------------------------------------------------------
    # 2. Leer contenido en memoria
    # ------------------------------------------------------------------
    content = await file.read()

    if len(content) == 0:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "El archivo CSV está vacío",
                "error_code": "CALIBRATION_CSV_EMPTY",
                "sugerencia": "Verifica que el archivo contenga datos antes de subirlo",
            },
        )

    # ------------------------------------------------------------------
    # 3. Parsear CSV con pandas (UTF-8, separador coma)
    # ------------------------------------------------------------------
    try:
        df = pd.read_csv(io.BytesIO(content), encoding="utf-8", sep=",", decimal=".")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "El archivo no está en encoding UTF-8",
                "error_code": "CALIBRATION_CSV_ENCODING",
                "sugerencia": "Exporta el CSV con encoding UTF-8 (no Latin-1 / ISO-8859-1)",
            },
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": f"Error parseando CSV: {exc}",
                "error_code": "CALIBRATION_CSV_PARSE_ERROR",
                "sugerencia": "Verifica que el separador sea coma (,) y el decimal sea punto (.)",
            },
        )

    # ------------------------------------------------------------------
    # 4. Validar columnas obligatorias
    # ------------------------------------------------------------------
    missing_cols = [c for c in COLUMNAS_OBLIGATORIAS if c not in df.columns]
    if missing_cols:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": f"Faltan columnas obligatorias: {missing_cols}",
                "error_code": "CALIBRATION_CSV_MISSING_COLS",
                "sugerencia": (
                    f"El CSV debe contener: {', '.join(COLUMNAS_OBLIGATORIAS)}. "
                    "Columnas opcionales: latitud, longitud"
                ),
            },
        )

    # ------------------------------------------------------------------
    # 5. Limpieza básica: eliminar filas con consumo negativo o nulo
    # ------------------------------------------------------------------
    filas_originales = len(df)
    df = df.dropna(subset=["consumo_m3"])
    df = df[df["consumo_m3"] >= 0]
    filas_limpias = len(df)

    if filas_limpias == 0:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "El CSV no tiene filas válidas después de limpieza (consumo_m3 nulo o negativo en todas)",
                "error_code": "CALIBRATION_CSV_NO_VALID_ROWS",
                "sugerencia": "Revisa que consumo_m3 tenga valores >= 0 y no nulos",
            },
        )

    # ------------------------------------------------------------------
    # 6. Verificar municipio existe en BD
    # ------------------------------------------------------------------
    mun_row = db.execute(
        text("SELECT id, codigo FROM municipios WHERE codigo = :cod"),
        {"cod": municipio_codigo},
    ).fetchone()

    if not mun_row:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Red hidráulica con código '{municipio_codigo}' no existe en la BD",
                "error_code": "CALIBRATION_MUNICIPIO_NOT_FOUND",
                "sugerencia": "Consulta GET /api/v1/municipios para ver los códigos válidos",
            },
        )

    municipio_id: int = mun_row[0]

    # ------------------------------------------------------------------
    # 7. Guardar CSV en archivo temporal para procesamiento asíncrono
    # ------------------------------------------------------------------
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    temp_filename = f"facturacion_{municipio_codigo}_{timestamp}_{uuid.uuid4().hex}.csv"

    # Debe ser una ruta compartida entre app y workers Celery.
    temp_dir = os.getenv("CALIBRATION_TMP_DIR", os.path.join(os.getcwd(), "tmp"))
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, temp_filename)

    with open(temp_path, "wb") as f:
        f.write(content)

    logger.info(
        "CSV recibido para calibración: usuario=%s municipio=%s registros_validos=%d/%d archivo_tmp=%s",
        current_user.get("username"),
        municipio_codigo,
        filas_limpias,
        filas_originales,
        temp_path,
    )

    # ------------------------------------------------------------------
    # 8. Lanzar pipeline en Celery (Fase 7.5b)
    # ------------------------------------------------------------------
    from core.celery_app import celery_app
    
    # 7.5-hardening: Migración a Celery y tabla tareas_async
    task = celery_app.send_task(
        "api.tasks.calibration.run_calibration_pipeline",
        kwargs={
            "temp_path": temp_path,
            "municipio_id": municipio_id,
            "municipio_codigo": municipio_codigo,
            "usuario_id": current_user["id"],
        },
        queue="simulacion_interactiva"
    )
    
    db.execute(text("""
        INSERT INTO tareas_async (id, tipo_tarea, referencia_id, municipio_id, estado)
        VALUES (:id, 'calibracion', :ref, :mun, 'PENDIENTE')
    """), {"id": task.id, "ref": municipio_id, "mun": municipio_id})
    db.commit()

    logger.info(
        "Pipeline calibración encolado en Celery: task_id=%s municipio=%s usuario_id=%s",
        task.id,
        municipio_codigo,
        current_user["id"],
    )

    # ------------------------------------------------------------------
    # 9. Respuesta 202
    # ------------------------------------------------------------------
    return JSONResponse(
        status_code=202,
        headers={"X-Async-Migration": "7.5"},
        content={
            "mensaje": "CSV recibido. Pipeline de calibración iniciado en background.",
            "archivo": file.filename,
            "registros": filas_limpias,
            "filas_descartadas": filas_originales - filas_limpias,
            "municipio": municipio_codigo,
            "task_id": task.id,
            "status_url": f"/api/v1/tareas/{task.id}",
            "estimated_seconds": 600,
            "proximo_paso": f"Consultar estado en /api/v1/tareas/{task.id}",
            "nota": "La calibración tarda ~5-10 minutos dependiendo del tamaño del CSV",
        },
    )


# ---------------------------------------------------------------------------
# GET /historial
# ---------------------------------------------------------------------------


@router.get(
    "/historial",
    summary="Historial de calibraciones por municipio",
)
def obtener_historial(
    municipio_codigo: str = Query(default="cerete", min_length=2, max_length=50),
    limite: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Devuelve el historial de calibraciones realizadas para un municipio.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`

    Respuesta incluye MAE antes/después y estado de cada calibración.
    """
    # Verificar tabla existe antes de consultar (puede no existir en Fase 3A)
    tabla_existe = db.execute(
        text(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'calibraciones'
            )
        """
        )
    ).scalar()

    if not tabla_existe:
        logger.warning("Tabla 'calibraciones' no existe aún. Ejecutar SQL de Fase 3B.")
        return {
            "municipio": municipio_codigo,
            "total": 0,
            "calibraciones": [],
            "aviso": "Tabla 'calibraciones' pendiente de migración (Fase 3B)",
        }

    resultados = db.execute(
        text(
            """
            SELECT
                c.id,
                c.municipio_id,
                c.periodo_mes,
                c.periodo_ano,
                c.nodos_ajustados,
                c.mae_antes,
                c.mae_despues,
                c.estado,
                c.ejecutado_por,
                c.creado_en
            FROM calibraciones c
            JOIN municipios m ON c.municipio_id = m.id
            WHERE m.codigo = :codigo
            ORDER BY c.creado_en DESC
            LIMIT :limite
        """
        ),
        {"codigo": municipio_codigo, "limite": limite},
    ).fetchall()

    calibraciones = []
    for row in resultados:
        mae_antes = float(row[5]) if row[5] is not None else None
        mae_despues = float(row[6]) if row[6] is not None else None

        mejora = None
        if mae_antes and mae_despues and mae_antes > 0:
            mejora = f"{((mae_antes - mae_despues) / mae_antes * 100):.1f}%"

        calibraciones.append(
            {
                "id": row[0],
                "municipio_id": row[1],
                "periodo": f"{row[2]}/{row[3]}",
                "nodos_ajustados": row[4],
                "mae_antes": mae_antes,
                "mae_despues": mae_despues,
                "mejora_mae": mejora,
                "estado": row[7],
                "ejecutado_por": row[8],
                "fecha": row[9].isoformat() if row[9] else None,
            }
        )

    logger.info(
        "Historial calibraciones consultado: municipio=%s registros=%d usuario=%s",
        municipio_codigo,
        len(calibraciones),
        current_user.get("username"),
    )

    return {
        "municipio": municipio_codigo,
        "total": len(calibraciones),
        "calibraciones": calibraciones,
    }


# ---------------------------------------------------------------------------
# GET /historial/{calibracion_id}
# ---------------------------------------------------------------------------


@router.get(
    "/historial/{calibracion_id}",
    summary="Detalle completo de una calibración específica",
)
def detalle_calibracion(
    calibracion_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"])),
):
    """
    Detalle de una calibración: métricas MAE, top nodos ajustados y backup de .inp.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    # Verificar tablas existen
    tablas = db.execute(
        text(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name IN ('calibraciones', 'nodos_ajustados')
        """
        )
    ).fetchall()
    nombres_tablas = {r[0] for r in tablas}

    if "calibraciones" not in nombres_tablas:
        raise HTTPException(
            status_code=503,
            detail={
                "detail": "Tabla 'calibraciones' no disponible aún",
                "error_code": "CALIBRATION_TABLE_MISSING",
                "sugerencia": "Ejecutar migración SQL 003_calibracion_tables.sql (Fase 3B)",
            },
        )

    # Obtener calibración principal
    cal = db.execute(
        text("SELECT * FROM calibraciones WHERE id = :id"),
        {"id": calibracion_id},
    ).fetchone()

    if not cal:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Calibración con id={calibracion_id} no encontrada",
                "error_code": "CALIBRATION_NOT_FOUND",
                "sugerencia": f"Verifica el ID. Lista disponible en GET /api/v1/calibracion/historial",
            },
        )

    # Obtener nodos ajustados (solo si la tabla existe)
    nodos_lista = []
    if "nodos_ajustados" in nombres_tablas:
        nodos_rows = db.execute(
            text(
                """
                SELECT
                    na.nodo_id,
                    n.tipo,
                    na.demanda_antes,
                    na.demanda_despues,
                    na.factor_aplicado,
                    na.presion_media_antes,
                    na.presion_media_despues
                FROM nodos_ajustados na
                JOIN nodos n ON na.nodo_id = n.id
                WHERE na.calibracion_id = :cal_id
                ORDER BY abs(na.demanda_despues - na.demanda_antes) DESC
                LIMIT 20
            """
            ),
            {"cal_id": calibracion_id},
        ).fetchall()

        for row in nodos_rows:
            demanda_antes = float(row[2]) if row[2] is not None else 0.0
            demanda_despues = float(row[3]) if row[3] is not None else 0.0
            cambio_pct = (
                f"{((demanda_despues - demanda_antes) / demanda_antes * 100):+.1f}%"
                if demanda_antes != 0
                else "N/A"
            )
            nodos_lista.append(
                {
                    "nodo_id": row[0],
                    "tipo": row[1],
                    "demanda_antes_lps": demanda_antes,
                    "demanda_despues_lps": demanda_despues,
                    "cambio_porcentual": cambio_pct,
                    "factor_aplicado": float(row[4]) if row[4] is not None else None,
                    "presion_antes_mca": float(row[5]) if row[5] is not None else None,
                    "presion_despues_mca": float(row[6]) if row[6] is not None else None,
                }
            )

    # Construir respuesta usando acceso por índice (Row de SQLAlchemy Core)
    cal_keys = cal._fields if hasattr(cal, "_fields") else cal.keys()
    cal_dict = dict(zip(cal_keys, cal))

    mae_antes = float(cal_dict["mae_antes"]) if cal_dict.get("mae_antes") is not None else None
    mae_despues = (
        float(cal_dict["mae_despues"]) if cal_dict.get("mae_despues") is not None else None
    )

    logger.info(
        "Detalle calibración consultado: id=%d usuario=%s",
        calibracion_id,
        current_user.get("username"),
    )

    return {
        "id": cal_dict["id"],
        "periodo": f"{cal_dict.get('periodo_mes')}/{cal_dict.get('periodo_ano')}",
        "estado": cal_dict.get("estado"),
        "metricas": {
            "mae_antes_mca": mae_antes,
            "mae_despues_mca": mae_despues,
            "nodos_ajustados": cal_dict.get("nodos_ajustados"),
            "factor_promedio": (
                float(cal_dict["factor_promedio"])
                if cal_dict.get("factor_promedio") is not None
                else None
            ),
        },
        "top_nodos_cambiados": nodos_lista,
        "archivo_inp_backup": cal_dict.get("archivo_inp_anterior"),
        "ejecutado_en": (
            cal_dict["creado_en"].isoformat() if cal_dict.get("creado_en") else None
        ),
    }


# ---------------------------------------------------------------------------
# POST /{id}/aprobar — Promover candidato a modelo activo (Semana 2)
# ---------------------------------------------------------------------------
class AprobarRequest(BaseModel):
    """Aprobación manual del candidato calibrado."""
    confirmar_sin_validacion: bool = Field(
        False,
        description=(
            "Obligatorio en true para aprobar una calibración 'calibrado_solo_facturacion' "
            "(sin mediciones de campo que la respalden)."
        ),
    )


@router.post(
    "/{calibracion_id}/aprobar",
    summary="Aprobar un candidato calibrado y promoverlo a modelo activo",
)
def aprobar_calibracion_endpoint(
    calibracion_id: int,
    request: Request,
    body: Optional[AprobarRequest] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"])),
):
    """
    Respalda `red_activa.inp` y lo reemplaza por el candidato de la calibración.

    - 404 si no existe; 409 si el estado no es aprobable, el candidato no existe
      o el modelo activo cambió después de generarlo (candidato obsoleto).
    - 422 si es 'calibrado_solo_facturacion' y no se confirma explícitamente.

    **Roles:** `admin`, `ingeniero`
    """
    from api.tasks.calibration import AprobacionError, aprobar_calibracion

    try:
        resultado = aprobar_calibracion(
            db,
            calibracion_id,
            current_user["id"],
            confirmar_sin_validacion=bool(body and body.confirmar_sin_validacion),
        )
    except AprobacionError as e:
        db.rollback()
        raise HTTPException(status_code=e.http_status, detail=str(e))

    # Refrescar resultados con el nuevo modelo activo (cola interactiva)
    try:
        from core.celery_app import celery_app, QUEUE_SIM_INTERACTIVA
        municipio_id = db.execute(
            text("SELECT municipio_id FROM calibraciones WHERE id = :id"), {"id": calibracion_id}
        ).scalar()
        task = celery_app.send_task(
            "tasks.simulation_tasks.simulate_municipio_task",
            args=[municipio_id],
            queue=QUEUE_SIM_INTERACTIVA,
        )
        resultado["simulacion_task_id"] = task.id
    except Exception as exc:  # broker caído: la aprobación ya quedó registrada
        logger.warning("No se pudo encolar la re-simulación tras aprobar %s: %s", calibracion_id, exc)
        resultado["simulacion_task_id"] = None

    logger.info("Calibración %d aprobada por %s", calibracion_id, current_user.get("username"))
    bitacora.registrar(
        bitacora.CALIBRACION_APROBADA, request=request, usuario=current_user,
        detalle={"calibracion_id": calibracion_id,
                 "confirmar_sin_validacion": bool(body and body.confirmar_sin_validacion)},
    )
    return resultado
