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

import io
import logging
import os
import uuid
from datetime import UTC, datetime

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import bitacora
from api.core.horario import iso_utc
from api.core.security import require_role
from api.deps import get_db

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
    nodos_ajustados: int | None = None
    mae_antes: float | None = None
    mae_despues: float | None = None
    mejora_mae: str | None = None
    estado: str  # "exitoso" | "sospechoso" | "en_proceso"
    ejecutado_por: int | None = None
    fecha: str | None = None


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
    red_id: int | None = Query(default=None, ge=1, description="Red (F6); si llega, manda sobre municipio_codigo"),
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
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": "El archivo no está en encoding UTF-8",
                "error_code": "CALIBRATION_CSV_ENCODING",
                "sugerencia": "Exporta el CSV con encoding UTF-8 (no Latin-1 / ISO-8859-1)",
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail={
                "detail": f"Error parseando CSV: {exc}",
                "error_code": "CALIBRATION_CSV_PARSE_ERROR",
                "sugerencia": "Verifica que el separador sea coma (,) y el decimal sea punto (.)",
            },
        ) from exc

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
                    f"El CSV debe contener: {', '.join(COLUMNAS_OBLIGATORIAS)}. Columnas opcionales: latitud, longitud"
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
    red = _red(db, red_id, municipio_codigo)
    mun_row = (red["id"], red["codigo"]) if red else None

    if not mun_row:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": (
                    f"La red {red_id} no existe"
                    if red_id is not None
                    else f"Red hidráulica con código '{municipio_codigo}' no existe en la BD"
                ),
                "error_code": "CALIBRATION_MUNICIPIO_NOT_FOUND",
                "sugerencia": "Consulta GET /api/v1/municipios para ver los códigos válidos",
            },
        )

    municipio_id: int = mun_row[0]
    municipio_codigo = mun_row[1]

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
    from core.tareas import encolar

    # F3: registro en tareas_async antes de enviar; la cola la decide task_routes
    task_id = encolar(
        db,
        "api.tasks.calibration.run_calibration_pipeline",
        tipo="calibracion",
        referencia_id=municipio_id,
        municipio_id=municipio_id,
        kwargs={
            "temp_path": temp_path,
            "municipio_id": municipio_id,
            "municipio_codigo": municipio_codigo,
            "usuario_id": current_user["id"],
        },
    )

    logger.info(
        "Pipeline calibración encolado en Celery: task_id=%s municipio=%s usuario_id=%s",
        task_id,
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
            "task_id": task_id,
            "status_url": f"/api/v1/tareas/{task_id}",
            "estimated_seconds": 600,
            "proximo_paso": f"Consultar estado en /api/v1/tareas/{task_id}",
            "nota": "La calibración tarda ~5-10 minutos dependiendo del tamaño del CSV",
        },
    )


# ---------------------------------------------------------------------------
# Utilidades de lectura (F6)
# ---------------------------------------------------------------------------

ROLES_LECTURA = ["admin", "gerencia", "ingeniero"]

MENSAJE_ESTADO = {
    "ejecutando": "La calibración está corriendo en el worker.",
    "pendiente_aprobacion": "Candidato validado contra mediciones de campo; pendiente de aprobación.",
    "calibrado_solo_facturacion": (
        "Candidato ajustado solo con facturación, SIN validación hidráulica "
        "contra mediciones de campo; pendiente de aprobación."
    ),
    "pechoso": "Candidato rechazado: empeora el ajuste o su MAE supera el criterio. El modelo activo no cambió.",
    "aprobado": "Candidato aprobado: es (o fue) el modelo activo.",
    "error": "La calibración terminó con error. El modelo activo no cambió.",
}


def _red(db: Session, red_id: int | None, municipio_codigo: str | None):
    """Fila (id, codigo, nombre) de la red por id (nuevo) o por código (anterior)."""
    if red_id is not None:
        return (
            db.execute(text("SELECT id, codigo, nombre FROM municipios WHERE id = :i"), {"i": red_id})
            .mappings()
            .first()
        )
    return (
        db.execute(text("SELECT id, codigo, nombre FROM municipios WHERE codigo = :c"), {"c": municipio_codigo})
        .mappings()
        .first()
    )


def _f(v):
    return float(v) if v is not None else None


def _iso(v):
    # Varias columnas de calibración son TIMESTAMP sin zona en UTC: siempre con desfase
    return iso_utc(v)


def _sha_activo(codigo: str) -> str | None:
    from api.tasks.calibration import _obtener_ruta_inp, sha256_archivo

    ruta = _obtener_ruta_inp(codigo)
    return sha256_archivo(ruta) if ruta and os.path.exists(ruta) else None


# ---------------------------------------------------------------------------
# GET /historial
# ---------------------------------------------------------------------------


@router.get(
    "/historial",
    summary="Historial de calibraciones de una red",
)
def obtener_historial(
    municipio_codigo: str = Query(default="cerete", min_length=2, max_length=50),
    red_id: int | None = Query(default=None, ge=1, description="Red (F6); si llega, manda sobre municipio_codigo"),
    limite: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
):
    """
    Calibraciones de la red, la más reciente primero, con MAE antes y después,
    estado, quién la ejecutó y quién la aprobó.

    **Roles requeridos:** `admin`, `gerencia`, `ingeniero`
    """
    red = _red(db, red_id, municipio_codigo)
    codigo = red["codigo"] if red else municipio_codigo
    if red is None:
        return {"municipio": codigo, "red_id": red_id, "total": 0, "calibraciones": []}

    filas = (
        db.execute(
            text(
                """
            SELECT c.id, c.municipio_id, c.periodo_mes, c.periodo_ano, c.nodos_ajustados,
                   c.mae_antes, c.mae_despues, c.estado, c.ejecutado_por, c.creado_en,
                   c.completado_en, c.task_id, c.pares_validados, c.advertencia,
                   c.aprobado_por, c.aprobado_en,
                   ue.username AS ejecutado_por_usuario, ua.username AS aprobado_por_usuario
            FROM calibraciones c
            LEFT JOIN usuarios ue ON ue.id = c.ejecutado_por
            LEFT JOIN usuarios ua ON ua.id = c.aprobado_por
            WHERE c.municipio_id = :red
            ORDER BY c.creado_en DESC, c.id DESC
            LIMIT :limite
        """
            ),
            {"red": red["id"], "limite": limite},
        )
        .mappings()
        .all()
    )

    calibraciones = []
    for row in filas:
        mae_antes, mae_despues = _f(row["mae_antes"]), _f(row["mae_despues"])
        mejora = None
        if mae_antes and mae_despues is not None and mae_antes > 0:
            mejora = f"{((mae_antes - mae_despues) / mae_antes * 100):.1f}%"
        calibraciones.append(
            {
                "id": row["id"],
                "municipio_id": row["municipio_id"],
                "periodo": f"{row['periodo_mes']}/{row['periodo_ano']}",
                "nodos_ajustados": row["nodos_ajustados"],
                "mae_antes": mae_antes,
                "mae_despues": mae_despues,
                "mejora_mae": mejora,
                "pares_validados": row["pares_validados"],
                "estado": row["estado"],
                "mensaje": MENSAJE_ESTADO.get(row["estado"]),
                "advertencia": row["advertencia"],
                "ejecutado_por": row["ejecutado_por"],
                "ejecutado_por_usuario": row["ejecutado_por_usuario"],
                "aprobado_por_usuario": row["aprobado_por_usuario"],
                "aprobado_en": _iso(row["aprobado_en"]),
                "task_id": row["task_id"],
                "fecha": _iso(row["creado_en"]),
                "completado_en": _iso(row["completado_en"]),
            }
        )

    logger.info(
        "Historial calibraciones consultado: red=%s registros=%d usuario=%s",
        codigo,
        len(calibraciones),
        current_user.get("username"),
    )
    return {"municipio": codigo, "red_id": red["id"], "total": len(calibraciones), "calibraciones": calibraciones}


# ---------------------------------------------------------------------------
# GET /historial/{calibracion_id}
# ---------------------------------------------------------------------------


@router.get(
    "/historial/{calibracion_id}",
    summary="Detalle de una calibración: candidato frente al modelo activo",
)
def detalle_calibracion(
    calibracion_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
):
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
    from api.tasks.calibration import (
        ESTADO_SOLO_FACTURACION,
        ESTADOS_APROBABLES,
        FACTOR_MAX,
        FACTOR_MIN,
        FRASE_SIN_VALIDACION,
        MAE_UMBRAL_MCA,
    )

    cal = (
        db.execute(
            text("""
            SELECT c.*, m.codigo AS red_codigo, m.nombre AS red_nombre,
                   ue.username AS ejecutado_por_usuario, ua.username AS aprobado_por_usuario
            FROM calibraciones c
            JOIN municipios m ON m.id = c.municipio_id
            LEFT JOIN usuarios ue ON ue.id = c.ejecutado_por
            LEFT JOIN usuarios ua ON ua.id = c.aprobado_por
            WHERE c.id = :id
        """),
            {"id": calibracion_id},
        )
        .mappings()
        .first()
    )
    if not cal:
        raise HTTPException(
            status_code=404,
            detail={
                "detail": f"Calibración con id={calibracion_id} no encontrada",
                "error_code": "CALIBRATION_NOT_FOUND",
                "sugerencia": "Lista disponible en GET /api/v1/calibracion/historial",
            },
        )

    # Los ids de nodo se repiten entre redes: el join es por red
    nodos_rows = (
        db.execute(
            text("""
            SELECT na.nodo_id, n.tipo, na.demanda_antes, na.demanda_despues,
                   na.factor_aplicado, na.factor_calculado, na.fue_limitado,
                   ST_X(n.geom) AS lon, ST_Y(n.geom) AS lat
            FROM nodos_ajustados na
            LEFT JOIN nodos n ON n.id = na.nodo_id AND n.municipio_id = :red
            WHERE na.calibracion_id = :cal_id
            ORDER BY abs(na.demanda_despues - na.demanda_antes) DESC, na.nodo_id
        """),
            {"cal_id": calibracion_id, "red": cal["municipio_id"]},
        )
        .mappings()
        .all()
    )

    nodos = []
    for row in nodos_rows:
        antes, despues = _f(row["demanda_antes"]) or 0.0, _f(row["demanda_despues"]) or 0.0
        nodos.append(
            {
                "nodo_id": row["nodo_id"],
                "tipo": row["tipo"],
                "demanda_antes_lps": antes,
                "demanda_despues_lps": despues,
                "cambio_porcentual": f"{((despues - antes) / antes * 100):+.1f}%" if antes else None,
                "factor_aplicado": _f(row["factor_aplicado"]),
                "factor_calculado": _f(row["factor_calculado"]),
                # None en calibraciones anteriores a F6: no se sabe (no se supone)
                "fue_limitado": row["fue_limitado"],
                "lon": _f(row["lon"]),
                "lat": _f(row["lat"]),
            }
        )

    factores = [n["factor_aplicado"] for n in nodos if n["factor_aplicado"] is not None]
    con_dato = [n for n in nodos if n["fue_limitado"] is not None]
    sha_activo = _sha_activo(cal["red_codigo"])
    base_sha = cal.get("inp_base_sha256")
    candidato = cal.get("archivo_inp_candidato")
    obsoleto = bool(base_sha and sha_activo and base_sha != sha_activo and cal["estado"] != "aprobado")
    candidato_existe = bool(candidato and os.path.exists(candidato))
    aprobable = cal["estado"] in ESTADOS_APROBABLES and not obsoleto and candidato_existe
    mae_antes, mae_despues = _f(cal["mae_antes"]), _f(cal["mae_despues"])

    logger.info("Detalle calibración consultado: id=%d usuario=%s", calibracion_id, current_user.get("username"))
    return {
        "id": cal["id"],
        "red": {"id": cal["municipio_id"], "codigo": cal["red_codigo"], "nombre": cal["red_nombre"]},
        "periodo": f"{cal.get('periodo_mes')}/{cal.get('periodo_ano')}",
        "estado": cal["estado"],
        "mensaje": MENSAJE_ESTADO.get(cal["estado"]),
        "advertencia": cal.get("advertencia"),
        "metricas": {
            "mae_antes_mca": mae_antes,
            "mae_despues_mca": mae_despues,
            "mejora_mca": round(mae_antes - mae_despues, 4)
            if mae_antes is not None and mae_despues is not None
            else None,
            "criterio_mae_mca": MAE_UMBRAL_MCA,
            "pares_validados": cal.get("pares_validados"),
            "nodos_ajustados": cal.get("nodos_ajustados"),
            "factor_promedio": _f(cal.get("factor_promedio")),
        },
        "factores": {
            "rango": [FACTOR_MIN, FACTOR_MAX],
            "aplicados": len(factores),
            "limitados": sum(1 for n in con_dato if n["fue_limitado"]) if con_dato else None,
            "sin_dato_de_limite": len(nodos) - len(con_dato),
            "minimo": min(factores) if factores else None,
            "maximo": max(factores) if factores else None,
        },
        "nodos": nodos,
        "nodos_sin_ubicacion": sum(1 for n in nodos if n["lon"] is None),
        # Compatibilidad: los 20 de mayor cambio
        "top_nodos_cambiados": nodos[:20],
        "modelo": {
            "activo_sha256": sha_activo,
            "base_sha256": base_sha,
            "candidato_sha256": cal.get("candidato_sha256"),
            "aprobado_sha256": cal.get("modelo_aprobado_sha256"),
            "candidato_existe": candidato_existe,
            "obsoleto": obsoleto,
        },
        "aprobable": aprobable,
        "requiere_frase": cal["estado"] == ESTADO_SOLO_FACTURACION,
        "frase_confirmacion": FRASE_SIN_VALIDACION if cal["estado"] == ESTADO_SOLO_FACTURACION else None,
        "archivo_inp_backup": cal.get("archivo_inp_respaldo_aprobacion") or cal.get("archivo_inp_anterior"),
        "task_id": cal.get("task_id"),
        "ejecutado_por_usuario": cal.get("ejecutado_por_usuario"),
        "aprobado_por_usuario": cal.get("aprobado_por_usuario"),
        "aprobado_en": _iso(cal.get("aprobado_en")),
        "ejecutado_en": _iso(cal.get("creado_en")),
        "completado_en": _iso(cal.get("completado_en")),
    }


# ---------------------------------------------------------------------------
# GET /versiones — historial de versiones del modelo activo (F6)
# ---------------------------------------------------------------------------


@router.get("/versiones", summary="Versiones del modelo activo de una red")
def versiones_modelo(
    red_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(ROLES_LECTURA)),
):
    """
    Modelo activo (SHA-256 y fecha del archivo) y cada aprobación que lo
    reemplazó, con quién aprobó, cuándo, con qué validación y el respaldo del
    modelo anterior. Hasta F11 (tabla `modelos_version`) la historia sale de
    `calibraciones` aprobadas: una carga manual del `.inp` no aparece aquí.
    """
    red = _red(db, red_id, None)
    if red is None:
        raise HTTPException(status_code=404, detail="Red no encontrada")

    from api.tasks.calibration import _obtener_ruta_inp, sha256_archivo

    ruta = _obtener_ruta_inp(red["codigo"])
    activo = None
    if ruta and os.path.exists(ruta):
        activo = {
            "archivo": os.path.basename(ruta),
            "sha256": sha256_archivo(ruta),
            "modificado_en": datetime.fromtimestamp(os.path.getmtime(ruta), tz=UTC).isoformat(),
            "tamano_bytes": os.path.getsize(ruta),
        }

    filas = (
        db.execute(
            text("""
        SELECT c.id, c.aprobado_en, ua.username AS aprobado_por, c.estado,
               c.inp_base_sha256, c.modelo_aprobado_sha256, c.archivo_inp_respaldo_aprobacion,
               c.mae_antes, c.mae_despues, c.pares_validados, c.nodos_ajustados,
               c.confirmacion_texto, c.periodo_mes, c.periodo_ano
        FROM calibraciones c
        LEFT JOIN usuarios ua ON ua.id = c.aprobado_por
        WHERE c.municipio_id = :red AND c.aprobado_en IS NOT NULL
        ORDER BY c.aprobado_en DESC, c.id DESC
    """),
            {"red": red["id"]},
        )
        .mappings()
        .all()
    )

    versiones = []
    for f in filas:
        versiones.append(
            {
                "calibracion_id": f["id"],
                "aprobado_en": _iso(f["aprobado_en"]),
                "aprobado_por": f["aprobado_por"],
                "periodo": f"{f['periodo_mes']}/{f['periodo_ano']}",
                "sha256_anterior": f["inp_base_sha256"],
                "sha256": f["modelo_aprobado_sha256"],
                "respaldo_anterior": os.path.basename(f["archivo_inp_respaldo_aprobacion"])
                if f["archivo_inp_respaldo_aprobacion"]
                else None,
                "validado_en_campo": bool(f["pares_validados"]),
                "sin_validacion_confirmado": f["confirmacion_texto"],
                "mae_antes": _f(f["mae_antes"]),
                "mae_despues": _f(f["mae_despues"]),
                "nodos_ajustados": f["nodos_ajustados"],
                "es_activo": bool(activo and f["modelo_aprobado_sha256"] == activo["sha256"]),
            }
        )

    return {
        "red": {"id": red["id"], "codigo": red["codigo"], "nombre": red["nombre"]},
        "activo": activo,
        "activo_desde_calibracion": next((v["calibracion_id"] for v in versiones if v["es_activo"]), None),
        "versiones": versiones,
        "nota": (
            "Versiones registradas por aprobación de calibraciones. Una importación o carga manual del modelo "
            "no queda en esta lista hasta F11 (repositorio de modelos)."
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
    confirmacion_texto: str | None = Field(
        None,
        max_length=200,
        description=(
            "F6: frase escrita por quien aprueba un candidato sin validación de campo. "
            "Si llega, debe ser exactamente la de `frase_confirmacion` del detalle."
        ),
    )


@router.post(
    "/{calibracion_id}/aprobar",
    summary="Aprobar un candidato calibrado y promoverlo a modelo activo",
)
def aprobar_calibracion_endpoint(
    calibracion_id: int,
    request: Request,
    body: AprobarRequest | None = None,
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
            confirmacion_texto=body.confirmacion_texto if body else None,
        )
    except AprobacionError as e:
        db.rollback()
        raise HTTPException(status_code=e.http_status, detail=str(e)) from e

    # Refrescar resultados con el nuevo modelo activo (cola interactiva)
    try:
        from core.celery_app import celery_app

        municipio_id = db.execute(
            text("SELECT municipio_id FROM calibraciones WHERE id = :id"), {"id": calibracion_id}
        ).scalar()
        task = celery_app.send_task(
            "tasks.simulation_tasks.simular_red_interactiva",
            args=[municipio_id],
        )
        resultado["simulacion_task_id"] = task.id
    except Exception as exc:  # broker caído: la aprobación ya quedó registrada
        logger.warning("No se pudo encolar la re-simulación tras aprobar %s: %s", calibracion_id, exc, exc_info=True)
        resultado["simulacion_task_id"] = None

    logger.info("Calibración %d aprobada por %s", calibracion_id, current_user.get("username"))
    bitacora.registrar(
        bitacora.CALIBRACION_APROBADA,
        request=request,
        usuario=current_user,
        detalle={
            "calibracion_id": calibracion_id,
            "confirmar_sin_validacion": bool(body and body.confirmar_sin_validacion),
            "confirmacion_texto": body.confirmacion_texto if body else None,
            "estado_previo": resultado.get("estado_previo"),
            "modelo_sha256": resultado.get("modelo_sha256"),
        },
    )
    return resultado
