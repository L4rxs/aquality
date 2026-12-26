# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Calibración automática: lectura del CSV, historial, comparación y aprobación (F10a).

Antes vivía en ``api/routers/calibration.py``. Aquí quedan las reglas: columnas
obligatorias y limpieza del CSV de facturación, la red por id o por código,
el archivo temporal compartido con el worker, el encolado del *pipeline*, la
comparación del candidato con el modelo activo (obsoleto, aprobable, frase
obligatoria) y la aprobación con su re-simulación. El *pipeline* y la
promoción del ``.inp`` siguen en ``api/tasks/calibration.py``.
"""

from __future__ import annotations

import io
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.column_lists import columns
from api.core.errores import ErrorDeDominio
from api.core.horario import iso_utc
from api.services import documentos
from core.tareas import encolar

logger = logging.getLogger(__name__)

# Columnas obligatorias del CSV de facturación (Fase 3)
COLUMNAS_OBLIGATORIAS = ["conexion_id", "periodo_mes", "periodo_ano", "consumo_m3"]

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


@dataclass(frozen=True)
class CsvFacturacion:
    """CSV de facturación ya validado: contenido original y conteo de filas."""

    contenido: bytes
    filas_originales: int
    filas_validas: int


def _f(valor: Any) -> float | None:
    return float(valor) if valor is not None else None


def _error_csv(detalle: str, error_code: str, sugerencia: str) -> ErrorDeDominio:
    return ErrorDeDominio(400, detalle, error_code=error_code, sugerencia=sugerencia)


def validar_csv(nombre_archivo: str | None, contenido: bytes) -> CsvFacturacion:
    """Extensión, codificación, columnas obligatorias y al menos una fila con consumo >= 0."""
    if not (nombre_archivo or "").lower().endswith(".csv"):
        raise _error_csv(
            "Solo se aceptan archivos con extensión .csv",
            "CALIBRATION_CSV_INVALID_EXT",
            "Asegúrate de subir un archivo .csv (no .xlsx, .txt, etc.)",
        )
    if len(contenido) == 0:
        raise _error_csv(
            "El archivo CSV está vacío",
            "CALIBRATION_CSV_EMPTY",
            "Verifica que el archivo contenga datos antes de subirlo",
        )
    try:
        df = pd.read_csv(io.BytesIO(contenido), encoding="utf-8", sep=",", decimal=".")
    except UnicodeDecodeError as exc:
        raise _error_csv(
            "El archivo no está en encoding UTF-8",
            "CALIBRATION_CSV_ENCODING",
            "Exporta el CSV con encoding UTF-8 (no Latin-1 / ISO-8859-1)",
        ) from exc
    except Exception as exc:
        raise _error_csv(
            f"Error parseando CSV: {exc}",
            "CALIBRATION_CSV_PARSE_ERROR",
            "Verifica que el separador sea coma (,) y el decimal sea punto (.)",
        ) from exc

    faltan = [c for c in COLUMNAS_OBLIGATORIAS if c not in df.columns]
    if faltan:
        raise _error_csv(
            f"Faltan columnas obligatorias: {faltan}",
            "CALIBRATION_CSV_MISSING_COLS",
            f"El CSV debe contener: {', '.join(COLUMNAS_OBLIGATORIAS)}. Columnas opcionales: latitud, longitud",
        )

    originales = len(df)
    df = df.dropna(subset=["consumo_m3"])
    df = df[df["consumo_m3"] >= 0]
    if len(df) == 0:
        raise _error_csv(
            "El CSV no tiene filas válidas después de limpieza (consumo_m3 nulo o negativo en todas)",
            "CALIBRATION_CSV_NO_VALID_ROWS",
            "Revisa que consumo_m3 tenga valores >= 0 y no nulos",
        )
    return CsvFacturacion(contenido=contenido, filas_originales=originales, filas_validas=len(df))


def red(db: Session, red_id: int | None, codigo: str | None) -> dict[str, Any] | None:
    """Fila (id, codigo, nombre) de la red por id (F6) o, si no llega, por código. Nunca se supone una red."""
    if red_id is None and codigo is None:
        raise ErrorDeDominio(422, "Indique la red: red_id o red_codigo", error_code="CALIBRATION_RED_REQUIRED")
    if red_id is not None:
        fila = db.execute(text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE id = :i"), {"i": red_id})
    else:
        fila = db.execute(
            text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE code = :c"), {"c": codigo}
        )
    encontrada = fila.mappings().first()
    return dict(encontrada) if encontrada else None


def encolar_pipeline(
    db: Session, csv: CsvFacturacion, red_id: int | None, codigo: str | None, usuario: dict[str, Any]
) -> dict[str, Any]:
    """Guarda el CSV en la carpeta compartida con el worker y encola el *pipeline*.

    Devuelve ``task_id``, el código de la red y la ruta temporal.
    """
    fila = red(db, red_id, codigo)
    if not fila:
        raise ErrorDeDominio(
            404,
            f"La red {red_id} no existe"
            if red_id is not None
            else f"Red hidráulica con código '{codigo}' no existe en la BD",
            error_code="CALIBRATION_RED_NOT_FOUND",
            sugerencia="Consulta GET /api/v1/redes para ver los códigos válidos",
        )
    id_red: int = fila["id"]
    codigo = fila["codigo"]

    sello = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    # F11: el CSV va al almacén de objetos (la API y el worker pueden estar en servidores distintos)
    ruta = documentos.guardar_bytes(
        f"temporales/calibracion/facturacion_{codigo}_{sello}_{uuid.uuid4().hex}.csv",
        csv.contenido,
        tipo_contenido="text/csv",
    )
    logger.info(
        "CSV recibido para calibración: usuario=%s red=%s registros_validos=%d/%d archivo_tmp=%s",
        usuario.get("username"),
        codigo,
        csv.filas_validas,
        csv.filas_originales,
        ruta,
    )

    # F3: registro en async_tasks antes de enviar; la cola la decide task_routes
    task_id = encolar(
        db,
        "api.tasks.calibration.run_calibration_pipeline",
        tipo="calibracion",
        referencia_id=id_red,
        red_id=id_red,
        kwargs={"temp_path": ruta, "red_id": id_red, "red_codigo": codigo, "usuario_id": usuario["id"]},
    )
    logger.info(
        "Pipeline calibración encolado en Celery: task_id=%s red=%s usuario_id=%s",
        task_id,
        codigo,
        usuario["id"],
    )
    return {"task_id": task_id, "codigo": codigo, "ruta": ruta}


def sha_activo(codigo: str) -> str | None:
    """SHA-256 del modelo activo de la red (F11: versión activa del ``ModelStore``), o None si no tiene."""
    from api.tasks.calibration import _obtener_ruta_inp, sha256_archivo

    ruta = _obtener_ruta_inp(codigo)
    return sha256_archivo(ruta) if ruta and os.path.exists(ruta) else None


def historial(db: Session, red_id: int | None, codigo: str | None, limite: int) -> dict[str, Any]:
    """Calibraciones de la red, la más reciente primero, con MAE, estado y usuarios."""
    fila_red = red(db, red_id, codigo)
    if fila_red is None:
        return {"red": codigo, "red_id": red_id, "total": 0, "calibraciones": []}

    filas = (
        db.execute(
            text("""
            SELECT c.id, c.network_id AS red_id, c.period_month AS periodo_mes, c.period_year AS periodo_ano,
                   c.adjusted_nodes AS nodos_ajustados,
                   c.mae_before AS mae_antes, c.mae_after AS mae_despues, c.status AS estado,
                   c.executed_by AS ejecutado_por, c.created_at AS creado_en,
                   c.completed_at AS completado_en, c.task_id, c.validated_pairs AS pares_validados,
                   c.warning AS advertencia,
                   c.approved_by AS aprobado_por, c.approved_at AS aprobado_en,
                   ue.username AS ejecutado_por_usuario, ua.username AS aprobado_por_usuario
            FROM calibrations c
            LEFT JOIN users ue ON ue.id = c.executed_by
            LEFT JOIN users ua ON ua.id = c.approved_by
            WHERE c.network_id = :red
            ORDER BY c.created_at DESC, c.id DESC
            LIMIT :limite
        """),
            {"red": fila_red["id"], "limite": limite},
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
                "red_id": row["red_id"],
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
                "aprobado_en": iso_utc(row["aprobado_en"]),
                "task_id": row["task_id"],
                "fecha": iso_utc(row["creado_en"]),
                "completado_en": iso_utc(row["completado_en"]),
            }
        )
    return {
        "red": fila_red["codigo"],
        "red_id": fila_red["id"],
        "total": len(calibraciones),
        "calibraciones": calibraciones,
    }


def _nodos_ajustados(db: Session, calibracion_id: int, red_id: int) -> list[dict[str, Any]]:
    """Nodos ajustados, el de mayor cambio primero (los ids de nodo se repiten entre redes)."""
    filas = (
        db.execute(
            text("""
            SELECT na.node_id AS nodo_id, n.type AS tipo, na.demand_before AS demanda_antes,
                   na.demand_after AS demanda_despues,
                   na.applied_factor AS factor_aplicado, na.computed_factor AS factor_calculado,
                   na.was_clamped AS fue_limitado,
                   ST_X(n.geom) AS lon, ST_Y(n.geom) AS lat
            FROM adjusted_nodes na
            LEFT JOIN nodes n ON n.id = na.node_id AND n.network_id = :red
            WHERE na.calibration_id = :cal_id
            ORDER BY abs(na.demand_after - na.demand_before) DESC, na.node_id
        """),
            {"cal_id": calibracion_id, "red": red_id},
        )
        .mappings()
        .all()
    )
    nodos = []
    for row in filas:
        antes, despues = _f(row["demanda_antes"]), _f(row["demanda_despues"])
        nodos.append(
            {
                "nodo_id": row["nodo_id"],
                "tipo": row["tipo"],
                "demanda_antes_lps": antes,
                "demanda_despues_lps": despues,
                "cambio_porcentual": f"{((despues - antes) / antes * 100):+.1f}%"
                if antes and despues is not None
                else None,
                "factor_aplicado": _f(row["factor_aplicado"]),
                "factor_calculado": _f(row["factor_calculado"]),
                # None en calibraciones anteriores a F6: no se sabe (no se supone)
                "fue_limitado": row["fue_limitado"],
                "lon": _f(row["lon"]),
                "lat": _f(row["lat"]),
            }
        )
    return nodos


def detalle(db: Session, calibracion_id: int) -> dict[str, Any]:
    """Candidato frente al modelo activo: métricas, factores, nodos, obsoleto y aprobable (F6)."""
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
            text(f"""
            SELECT {columns("calibrations", "c")}, m.code AS red_codigo, m.name AS red_nombre,
                   ue.username AS ejecutado_por_usuario, ua.username AS aprobado_por_usuario
            FROM calibrations c
            JOIN networks m ON m.id = c.network_id
            LEFT JOIN users ue ON ue.id = c.executed_by
            LEFT JOIN users ua ON ua.id = c.approved_by
            WHERE c.id = :id
        """),
            {"id": calibracion_id},
        )
        .mappings()
        .first()
    )
    if not cal:
        raise ErrorDeDominio(
            404,
            f"Calibración con id={calibracion_id} no encontrada",
            error_code="CALIBRATION_NOT_FOUND",
            sugerencia="Lista disponible en GET /api/v1/calibracion/historial",
        )

    nodos = _nodos_ajustados(db, calibracion_id, cal["red_id"])
    factores = [n["factor_aplicado"] for n in nodos if n["factor_aplicado"] is not None]
    con_dato = [n for n in nodos if n["fue_limitado"] is not None]
    activo = sha_activo(cal["red_codigo"])
    base_sha = cal.get("inp_base_sha256")
    candidato = cal.get("archivo_inp_candidato")
    obsoleto = bool(base_sha and activo and base_sha != activo and cal["estado"] != "aprobado")
    candidato_existe = documentos.existe(candidato)
    aprobable = cal["estado"] in ESTADOS_APROBABLES and not obsoleto and candidato_existe
    mae_antes, mae_despues = _f(cal["mae_antes"]), _f(cal["mae_despues"])
    solo_facturacion = cal["estado"] == ESTADO_SOLO_FACTURACION

    return {
        "id": cal["id"],
        "red": {"id": cal["red_id"], "codigo": cal["red_codigo"], "nombre": cal["red_nombre"]},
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
            "activo_sha256": activo,
            "base_sha256": base_sha,
            "candidato_sha256": cal.get("candidato_sha256"),
            "aprobado_sha256": cal.get("modelo_aprobado_sha256"),
            "candidato_existe": candidato_existe,
            "obsoleto": obsoleto,
        },
        "aprobable": aprobable,
        "requiere_frase": solo_facturacion,
        "frase_confirmacion": FRASE_SIN_VALIDACION if solo_facturacion else None,
        "archivo_inp_backup": cal.get("archivo_inp_respaldo_aprobacion") or cal.get("archivo_inp_anterior"),
        "task_id": cal.get("task_id"),
        "ejecutado_por_usuario": cal.get("ejecutado_por_usuario"),
        "aprobado_por_usuario": cal.get("aprobado_por_usuario"),
        "aprobado_en": iso_utc(cal.get("aprobado_en")),
        "ejecutado_en": iso_utc(cal.get("creado_en")),
        "completado_en": iso_utc(cal.get("completado_en")),
    }


def versiones(db: Session, red_id: int) -> dict[str, Any]:
    """Modelo activo (SHA-256 y fecha) y cada aprobación que lo reemplazó (hasta F11)."""
    fila_red = red(db, red_id, None)
    if fila_red is None:
        raise ErrorDeDominio(404, "Red no encontrada")

    from api.tasks.calibration import _obtener_ruta_inp, sha256_archivo

    ruta = _obtener_ruta_inp(fila_red["codigo"])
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
        SELECT c.id, c.approved_at AS aprobado_en, ua.username AS aprobado_por, c.status AS estado,
               c.inp_base_sha256, c.approved_model_sha256 AS modelo_aprobado_sha256,
               c.approval_backup_inp_file AS archivo_inp_respaldo_aprobacion,
               c.mae_before AS mae_antes, c.mae_after AS mae_despues, c.validated_pairs AS pares_validados,
               c.adjusted_nodes AS nodos_ajustados,
               c.confirmation_text AS confirmacion_texto, c.period_month AS periodo_mes, c.period_year AS periodo_ano
        FROM calibrations c
        LEFT JOIN users ua ON ua.id = c.approved_by
        WHERE c.network_id = :red AND c.approved_at IS NOT NULL
        ORDER BY c.approved_at DESC, c.id DESC
    """),
            {"red": fila_red["id"]},
        )
        .mappings()
        .all()
    )
    lista = [
        {
            "calibracion_id": f["id"],
            "aprobado_en": iso_utc(f["aprobado_en"]),
            "aprobado_por": f["aprobado_por"],
            "periodo": f"{f['periodo_mes']}/{f['periodo_ano']}",
            "sha256_anterior": f["inp_base_sha256"],
            "sha256": f["modelo_aprobado_sha256"],
            "respaldo_anterior": documentos.nombre_de(f["archivo_inp_respaldo_aprobacion"])
            if f["archivo_inp_respaldo_aprobacion"]
            else None,
            "validado_en_campo": bool(f["pares_validados"]),
            "sin_validacion_confirmado": f["confirmacion_texto"],
            "mae_antes": _f(f["mae_antes"]),
            "mae_despues": _f(f["mae_despues"]),
            "nodos_ajustados": f["nodos_ajustados"],
            "es_activo": bool(activo and f["modelo_aprobado_sha256"] == activo["sha256"]),
        }
        for f in filas
    ]
    return {
        "red": {"id": fila_red["id"], "codigo": fila_red["codigo"], "nombre": fila_red["nombre"]},
        "activo": activo,
        "activo_desde_calibracion": next((v["calibracion_id"] for v in lista if v["es_activo"]), None),
        "versiones": lista,
        "nota": (
            "Versiones registradas por aprobación de calibraciones. Una importación o carga manual del modelo "
            "no queda en esta lista hasta F11 (repositorio de modelos)."
        ),
    }


def aprobar(
    db: Session,
    calibracion_id: int,
    usuario: dict[str, Any],
    confirmar_sin_validacion: bool,
    confirmacion_texto: str | None,
) -> dict[str, Any]:
    """Promueve el candidato a modelo activo y encola la re-simulación interactiva.

    Los rechazos de ``aprobar_calibracion`` (404, 409, 422) se devuelven con su
    código. Si el broker no responde, la aprobación ya quedó registrada y
    ``simulacion_task_id`` es None.
    """
    from api.tasks.calibration import AprobacionError, aprobar_calibracion

    try:
        resultado: dict[str, Any] = aprobar_calibracion(
            db,
            calibracion_id,
            usuario["id"],
            confirmar_sin_validacion=confirmar_sin_validacion,
            confirmacion_texto=confirmacion_texto,
        )
    except AprobacionError as e:
        db.rollback()
        raise ErrorDeDominio(e.http_status, str(e)) from e

    try:
        red_id = db.execute(
            text("SELECT network_id AS red_id FROM calibrations WHERE id = :id"), {"id": calibracion_id}
        ).scalar_one()
        resultado["simulacion_task_id"] = encolar(
            db,
            "tasks.simulation_tasks.simular_red_interactiva",
            tipo="simulacion",
            referencia_id=red_id,
            red_id=red_id,
            args=[red_id],
        )
    except Exception as exc:  # broker caído: la aprobación ya quedó registrada
        logger.warning("No se pudo encolar la re-simulación tras aprobar %s: %s", calibracion_id, exc, exc_info=True)
        resultado["simulacion_task_id"] = None
    logger.info("Calibración %d aprobada por %s", calibracion_id, usuario.get("username"))
    return resultado
