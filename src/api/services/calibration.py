# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Automatic calibration: CSV reading, history, comparison and approval (F10a).

It used to live in the calibration router. Here are the rules: required columns and
clean-up of the billing CSV, the network by id or code, the temporary file shared with the
worker, enqueueing the pipeline, the comparison of the candidate with the active model
(outdated, approvable, required phrase) and the approval with its re-simulation. The
pipeline and the promotion of the ``.inp`` stay in ``api/tasks/calibration.py``.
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
from api.core.errors import DomainError
from api.core.local_time import iso_utc
from api.services import documents
from core.tracked_task import enqueue

logger = logging.getLogger(__name__)

# Required columns of the billing CSV (phase 3)
REQUIRED_COLUMNS = ["conexion_id", "periodo_mes", "periodo_ano", "consumo_m3"]

STATUS_MESSAGE = {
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
class BillingCsv:
    """Billing CSV already validated: original content and row count."""

    content: bytes
    original_rows: int
    valid_rows: int


def _f(value: Any) -> float | None:
    return float(value) if value is not None else None


def _error_csv(detail: str, error_code: str, suggestion: str) -> DomainError:
    return DomainError(400, detail, error_code=error_code, sugerencia=suggestion)


def validate_csv(file_name: str | None, content: bytes) -> BillingCsv:
    """Extension, encoding, required columns and at least one row with consumption >= 0."""
    if not (file_name or "").lower().endswith(".csv"):
        raise _error_csv(
            "Solo se aceptan archivos con extensión .csv",
            "CALIBRATION_CSV_INVALID_EXT",
            "Asegúrate de subir un archivo .csv (no .xlsx, .txt, etc.)",
        )
    if len(content) == 0:
        raise _error_csv(
            "El archivo CSV está vacío",
            "CALIBRATION_CSV_EMPTY",
            "Verifica que el archivo contenga datos antes de subirlo",
        )
    try:
        df = pd.read_csv(io.BytesIO(content), encoding="utf-8", sep=",", decimal=".")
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

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise _error_csv(
            f"Faltan columnas obligatorias: {missing}",
            "CALIBRATION_CSV_MISSING_COLS",
            f"El CSV debe contener: {', '.join(REQUIRED_COLUMNS)}. Columnas opcionales: latitud, longitud",
        )

    original_items = len(df)
    df = df.dropna(subset=["consumo_m3"])
    df = df[df["consumo_m3"] >= 0]
    if len(df) == 0:
        raise _error_csv(
            "El CSV no tiene filas válidas después de limpieza (consumo_m3 nulo o negativo en todas)",
            "CALIBRATION_CSV_NO_VALID_ROWS",
            "Revisa que consumo_m3 tenga valores >= 0 y no nulos",
        )
    return BillingCsv(content=content, original_rows=original_items, valid_rows=len(df))


def network(db: Session, network_id: int | None, code: str | None) -> dict[str, Any] | None:
    """Row (id, code, name) of the network by id (F6) or, if absent, by code. A network is never assumed."""
    if network_id is None and code is None:
        raise DomainError(422, "Indique la red: red_id o red_codigo", error_code="CALIBRATION_RED_REQUIRED")
    if network_id is not None:
        row = db.execute(
            text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE id = :i"), {"i": network_id}
        )
    else:
        row = db.execute(text("SELECT id, code AS codigo, name AS nombre FROM networks WHERE code = :c"), {"c": code})
    found_item = row.mappings().first()
    return dict(found_item) if found_item else None


def enqueue_pipeline(
    db: Session, csv: BillingCsv, network_id: int | None, code: str | None, user: dict[str, Any]
) -> dict[str, Any]:
    """Stores the CSV where the worker can read it and enqueues the pipeline.

    Returns ``task_id``, the network's code and the temporary path.
    """
    row = network(db, network_id, code)
    if not row:
        raise DomainError(
            404,
            f"La red {network_id} no existe"
            if network_id is not None
            else f"Red hidráulica con código '{code}' no existe en la BD",
            error_code="CALIBRATION_RED_NOT_FOUND",
            sugerencia="Consulta GET /api/v1/redes para ver los códigos válidos",
        )
    owner_network_id: int = row["id"]
    code = row["codigo"]

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    # F11: the CSV goes to the object storage (the API and the worker may be on different servers)
    path = documents.save_bytes(
        f"temporales/calibracion/facturacion_{code}_{stamp}_{uuid.uuid4().hex}.csv",
        csv.content,
        content_type="text/csv",
    )
    logger.info(
        "CSV recibido para calibración: usuario=%s red=%s registros_validos=%d/%d archivo_tmp=%s",
        user.get("username"),
        code,
        csv.valid_rows,
        csv.original_rows,
        path,
    )

    # F3: recorded in async_tasks before sending; task_routes decides the queue
    task_id = enqueue(
        db,
        "api.tasks.calibration.run_calibration_pipeline",
        kind="calibracion",
        reference_id=owner_network_id,
        network_id=owner_network_id,
        kwargs={"temp_path": path, "red_id": owner_network_id, "red_codigo": code, "usuario_id": user["id"]},
    )
    logger.info(
        "Pipeline calibración encolado en Celery: task_id=%s red=%s usuario_id=%s",
        task_id,
        code,
        user["id"],
    )
    return {"task_id": task_id, "codigo": code, "ruta": path}


def active_sha(code: str) -> str | None:
    """SHA-256 of the network's active model (F11: active version in the ``ModelStore``), or None if it has none."""
    from api.tasks.calibration import _obtener_ruta_inp, sha256_archivo

    path = _obtener_ruta_inp(code)
    return sha256_archivo(path) if path and os.path.exists(path) else None


def history(db: Session, network_id: int | None, code: str | None, limit: int) -> dict[str, Any]:
    """Calibrations of the network, most recent first, with MAE, status and users."""
    network_row = network(db, network_id, code)
    if network_row is None:
        return {"red": code, "red_id": network_id, "total": 0, "calibraciones": []}

    rows = (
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
            {"red": network_row["id"], "limite": limit},
        )
        .mappings()
        .all()
    )
    calibrations = []
    for row in rows:
        mae_before, mae_after = _f(row["mae_antes"]), _f(row["mae_despues"])
        improvement = None
        if mae_before and mae_after is not None and mae_before > 0:
            improvement = f"{((mae_before - mae_after) / mae_before * 100):.1f}%"
        calibrations.append(
            {
                "id": row["id"],
                "red_id": row["red_id"],
                "periodo": f"{row['periodo_mes']}/{row['periodo_ano']}",
                "nodos_ajustados": row["nodos_ajustados"],
                "mae_antes": mae_before,
                "mae_despues": mae_after,
                "mejora_mae": improvement,
                "pares_validados": row["pares_validados"],
                "estado": row["estado"],
                "mensaje": STATUS_MESSAGE.get(row["estado"]),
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
        "red": network_row["codigo"],
        "red_id": network_row["id"],
        "total": len(calibrations),
        "calibraciones": calibrations,
    }


def _adjusted_nodes(db: Session, calibration_id: int, network_id: int) -> list[dict[str, Any]]:
    """Adjusted nodes, largest change first (node ids repeat between networks)."""
    rows = (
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
            {"cal_id": calibration_id, "red": network_id},
        )
        .mappings()
        .all()
    )
    nodes = []
    for row in rows:
        before, after = _f(row["demanda_antes"]), _f(row["demanda_despues"])
        nodes.append(
            {
                "nodo_id": row["nodo_id"],
                "tipo": row["tipo"],
                "demanda_antes_lps": before,
                "demanda_despues_lps": after,
                "cambio_porcentual": f"{((after - before) / before * 100):+.1f}%"
                if before and after is not None
                else None,
                "factor_aplicado": _f(row["factor_aplicado"]),
                "factor_calculado": _f(row["factor_calculado"]),
                # None in calibrations from before F6: unknown (not assumed)
                "fue_limitado": row["fue_limitado"],
                "lon": _f(row["lon"]),
                "lat": _f(row["lat"]),
            }
        )
    return nodes


def detail(db: Session, calibration_id: int) -> dict[str, Any]:
    """Candidate against the active model: metrics, factors, nodes, outdated and approvable (F6)."""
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
            {"id": calibration_id},
        )
        .mappings()
        .first()
    )
    if not cal:
        raise DomainError(
            404,
            f"Calibración con id={calibration_id} no encontrada",
            error_code="CALIBRATION_NOT_FOUND",
            sugerencia="Lista disponible en GET /api/v1/calibracion/historial",
        )

    nodes = _adjusted_nodes(db, calibration_id, cal["red_id"])
    factors = [n["factor_aplicado"] for n in nodes if n["factor_aplicado"] is not None]
    with_value = [n for n in nodes if n["fue_limitado"] is not None]
    is_active = active_sha(cal["red_codigo"])
    base_sha = cal.get("inp_base_sha256")
    candidate = cal.get("archivo_inp_candidato")
    stale = bool(base_sha and is_active and base_sha != is_active and cal["estado"] != "aprobado")
    candidate_exists = documents.exists(candidate)
    approvable = cal["estado"] in ESTADOS_APROBABLES and not stale and candidate_exists
    mae_before, mae_after = _f(cal["mae_antes"]), _f(cal["mae_despues"])
    billing_only = cal["estado"] == ESTADO_SOLO_FACTURACION

    return {
        "id": cal["id"],
        "red": {"id": cal["red_id"], "codigo": cal["red_codigo"], "nombre": cal["red_nombre"]},
        "periodo": f"{cal.get('periodo_mes')}/{cal.get('periodo_ano')}",
        "estado": cal["estado"],
        "mensaje": STATUS_MESSAGE.get(cal["estado"]),
        "advertencia": cal.get("advertencia"),
        "metricas": {
            "mae_antes_mca": mae_before,
            "mae_despues_mca": mae_after,
            "mejora_mca": round(mae_before - mae_after, 4)
            if mae_before is not None and mae_after is not None
            else None,
            "criterio_mae_mca": MAE_UMBRAL_MCA,
            "pares_validados": cal.get("pares_validados"),
            "nodos_ajustados": cal.get("nodos_ajustados"),
            "factor_promedio": _f(cal.get("factor_promedio")),
        },
        "factores": {
            "rango": [FACTOR_MIN, FACTOR_MAX],
            "aplicados": len(factors),
            "limitados": sum(1 for n in with_value if n["fue_limitado"]) if with_value else None,
            "sin_dato_de_limite": len(nodes) - len(with_value),
            "minimo": min(factors) if factors else None,
            "maximo": max(factors) if factors else None,
        },
        "nodos": nodes,
        "nodos_sin_ubicacion": sum(1 for n in nodes if n["lon"] is None),
        # Compatibility: the 20 with the largest change
        "top_nodos_cambiados": nodes[:20],
        "modelo": {
            "activo_sha256": is_active,
            "base_sha256": base_sha,
            "candidato_sha256": cal.get("candidato_sha256"),
            "aprobado_sha256": cal.get("modelo_aprobado_sha256"),
            "candidato_existe": candidate_exists,
            "obsoleto": stale,
        },
        "aprobable": approvable,
        "requiere_frase": billing_only,
        "frase_confirmacion": FRASE_SIN_VALIDACION if billing_only else None,
        "archivo_inp_backup": cal.get("archivo_inp_respaldo_aprobacion") or cal.get("archivo_inp_anterior"),
        "task_id": cal.get("task_id"),
        "ejecutado_por_usuario": cal.get("ejecutado_por_usuario"),
        "aprobado_por_usuario": cal.get("aprobado_por_usuario"),
        "aprobado_en": iso_utc(cal.get("aprobado_en")),
        "ejecutado_en": iso_utc(cal.get("creado_en")),
        "completado_en": iso_utc(cal.get("completado_en")),
    }


def versions(db: Session, network_id: int) -> dict[str, Any]:
    """Active model (SHA-256 and date) and each approval that replaced it (until F11)."""
    network_row = network(db, network_id, None)
    if network_row is None:
        raise DomainError(404, "Red no encontrada")

    from api.tasks.calibration import _obtener_ruta_inp, sha256_archivo

    path = _obtener_ruta_inp(network_row["codigo"])
    is_active = None
    if path and os.path.exists(path):
        is_active = {
            "archivo": os.path.basename(path),
            "sha256": sha256_archivo(path),
            "modificado_en": datetime.fromtimestamp(os.path.getmtime(path), tz=UTC).isoformat(),
            "tamano_bytes": os.path.getsize(path),
        }

    rows = (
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
            {"red": network_row["id"]},
        )
        .mappings()
        .all()
    )
    items = [
        {
            "calibracion_id": f["id"],
            "aprobado_en": iso_utc(f["aprobado_en"]),
            "aprobado_por": f["aprobado_por"],
            "periodo": f"{f['periodo_mes']}/{f['periodo_ano']}",
            "sha256_anterior": f["inp_base_sha256"],
            "sha256": f["modelo_aprobado_sha256"],
            "respaldo_anterior": documents.name_of(f["archivo_inp_respaldo_aprobacion"])
            if f["archivo_inp_respaldo_aprobacion"]
            else None,
            "validado_en_campo": bool(f["pares_validados"]),
            "sin_validacion_confirmado": f["confirmacion_texto"],
            "mae_antes": _f(f["mae_antes"]),
            "mae_despues": _f(f["mae_despues"]),
            "nodos_ajustados": f["nodos_ajustados"],
            "es_activo": bool(is_active and f["modelo_aprobado_sha256"] == is_active["sha256"]),
        }
        for f in rows
    ]
    return {
        "red": {"id": network_row["id"], "codigo": network_row["codigo"], "nombre": network_row["nombre"]},
        "activo": is_active,
        "activo_desde_calibracion": next((v["calibracion_id"] for v in items if v["es_activo"]), None),
        "versiones": items,
        "nota": (
            "Versiones registradas por aprobación de calibraciones. Una importación o carga manual del modelo "
            "no queda en esta lista hasta F11 (repositorio de modelos)."
        ),
    }


def approve(
    db: Session,
    calibration_id: int,
    user: dict[str, Any],
    confirm_without_validation: bool,
    confirmation_text: str | None,
) -> dict[str, Any]:
    """Promotes the candidate to active model and enqueues the interactive re-simulation.

    The rejections of ``approve_calibration`` (404, 409, 422) are returned with their code. If
    the broker does not answer, the approval is already recorded and ``simulacion_task_id`` is
    None.
    """
    from api.tasks.calibration import AprobacionError, aprobar_calibracion

    try:
        result: dict[str, Any] = aprobar_calibracion(
            db,
            calibration_id,
            user["id"],
            confirmar_sin_validacion=confirm_without_validation,
            confirmacion_texto=confirmation_text,
        )
    except AprobacionError as e:
        db.rollback()
        raise DomainError(e.http_status, str(e)) from e

    try:
        network_id = db.execute(
            text("SELECT network_id AS red_id FROM calibrations WHERE id = :id"), {"id": calibration_id}
        ).scalar_one()
        result["simulacion_task_id"] = enqueue(
            db,
            "tasks.simulation_tasks.simular_red_interactiva",
            kind="simulacion",
            reference_id=network_id,
            network_id=network_id,
            args=[network_id],
        )
    except Exception as exc:  # broker down: the approval is already recorded
        logger.warning("No se pudo encolar la re-simulación tras aprobar %s: %s", calibration_id, exc, exc_info=True)
        result["simulacion_task_id"] = None
    logger.info("Calibración %d aprobada por %s", calibration_id, user.get("username"))
    return result
