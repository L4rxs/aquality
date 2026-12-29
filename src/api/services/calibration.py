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
# E1c: a roughness calibration is judged with the measurements that were not used to adjust it
ROUGHNESS_STATUS_MESSAGE = STATUS_MESSAGE | {
    "pendiente_aprobacion": "Mejora en las mediciones reservadas; pendiente de aprobación.",
    "pechoso": "No se puede aprobar: no mejora lo suficiente en las mediciones reservadas. El modelo activo no cambió.",
}


def status_message(calibration_type: str, status: str | None) -> str | None:
    messages = ROUGHNESS_STATUS_MESSAGE if calibration_type == "rugosidad" else STATUS_MESSAGE
    return messages.get(status or "")


def _judged_by(row: Any) -> tuple[float | None, float | None, int | None]:
    """Error of the active model and of the candidate, and pairs: at the holdout points in a roughness one (E1c)."""
    if row["type"] == "rugosidad":
        active = ((row["evaluation"] or {}).get("errors") or {}).get("active", {}).get("holdout")
        return active, _f(row["holdout_mae"]), row["holdout_pairs"]
    return _f(row["mae_before"]), _f(row["mae_after"]), row["validated_pairs"]


@dataclass(frozen=True)
class BillingCsv:
    """Billing CSV already validated: original content and row count."""

    content: bytes
    original_rows: int
    valid_rows: int


def _f(value: Any) -> float | None:
    return float(value) if value is not None else None


def _error_csv(detail: str, error_code: str, suggestion: str) -> DomainError:
    return DomainError(400, detail, error_code=error_code, suggestion=suggestion)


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
        raise DomainError(422, "Indique la red: network_id o network_code", error_code="CALIBRATION_RED_REQUIRED")
    if network_id is not None:
        row = db.execute(text("SELECT id, code, name FROM networks WHERE id = :i"), {"i": network_id})
    else:
        row = db.execute(text("SELECT id, code, name FROM networks WHERE code = :c"), {"c": code})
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
            suggestion="Consulta GET /api/v1/networks para ver los códigos válidos",
        )
    owner_network_id: int = row["id"]
    code = row["code"]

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
        kwargs={"temp_path": path, "network_id": owner_network_id, "network_code": code, "user_id": user["id"]},
    )
    logger.info(
        "Pipeline calibración encolado en Celery: task_id=%s red=%s usuario_id=%s",
        task_id,
        code,
        user["id"],
    )
    return {"task_id": task_id, "code": code, "path": path}


def active_sha(code: str) -> str | None:
    """SHA-256 of the network's active model (F11: active version in the ``ModelStore``), or None if it has none."""
    from api.tasks.calibration import _get_inp_path, file_sha256

    path = _get_inp_path(code)
    return file_sha256(path) if path and os.path.exists(path) else None


def history(db: Session, network_id: int | None, code: str | None, limit: int) -> dict[str, Any]:
    """Calibrations of the network, most recent first, with MAE, status and users."""
    network_row = network(db, network_id, code)
    if network_row is None:
        return {"network": code, "network_id": network_id, "total": 0, "calibrations": []}

    rows = (
        db.execute(
            text("""
            SELECT c.id, c.network_id, c.period_month, c.period_year,
                   c.adjusted_nodes,
                   c.mae_before, c.mae_after, c.status,
                   c.executed_by, c.created_at,
                   c.completed_at, c.task_id, c.validated_pairs,
                   c.warning, c.type, c.base_calibration_id, c.holdout_mae, c.holdout_pairs,
                   c.evaluation,
                   c.approved_by, c.approved_at,
                   ue.username AS executed_by_user, ua.username AS approved_by_user
            FROM calibrations c
            LEFT JOIN users ue ON ue.id = c.executed_by
            LEFT JOIN users ua ON ua.id = c.approved_by
            WHERE c.network_id = :network
            ORDER BY c.created_at DESC, c.id DESC
            LIMIT :limit
        """),
            {"network": network_row["id"], "limit": limit},
        )
        .mappings()
        .all()
    )
    calibrations = []
    for row in rows:
        mae_before, mae_after, pairs = _judged_by(row)
        improvement = None
        if mae_before and mae_after is not None and mae_before > 0:
            improvement = f"{((mae_before - mae_after) / mae_before * 100):.1f}%"
        calibrations.append(
            {
                "id": row["id"],
                "network_id": row["network_id"],
                "period": f"{row['period_month']}/{row['period_year']}",
                "type": row["type"],
                "base_calibration_id": row["base_calibration_id"],
                "adjusted_nodes": row["adjusted_nodes"],
                "mae_before": mae_before,
                "mae_after": mae_after,
                "mae_improvement": improvement,
                "validated_pairs": pairs,
                "status": row["status"],
                "message": status_message(row["type"], row["status"]),
                "warning": row["warning"],
                "executed_by": row["executed_by"],
                "executed_by_user": row["executed_by_user"],
                "approved_by_user": row["approved_by_user"],
                "approved_at": iso_utc(row["approved_at"]),
                "task_id": row["task_id"],
                "date": iso_utc(row["created_at"]),
                "completed_at": iso_utc(row["completed_at"]),
            }
        )
    return {
        "network": network_row["code"],
        "network_id": network_row["id"],
        "total": len(calibrations),
        "calibrations": calibrations,
    }


def _adjusted_nodes(db: Session, calibration_id: int, network_id: int) -> list[dict[str, Any]]:
    """Adjusted nodes, largest change first (node ids repeat between networks)."""
    rows = (
        db.execute(
            text("""
            SELECT na.node_id, n.type, na.demand_before,
                   na.demand_after,
                   na.applied_factor, na.computed_factor,
                   na.was_clamped,
                   ST_X(n.geom) AS lon, ST_Y(n.geom) AS lat
            FROM adjusted_nodes na
            LEFT JOIN nodes n ON n.id = na.node_id AND n.network_id = :network
            WHERE na.calibration_id = :cal_id
            ORDER BY abs(na.demand_after - na.demand_before) DESC, na.node_id
        """),
            {"cal_id": calibration_id, "network": network_id},
        )
        .mappings()
        .all()
    )
    nodes = []
    for row in rows:
        before, after = _f(row["demand_before"]), _f(row["demand_after"])
        nodes.append(
            {
                "node_id": row["node_id"],
                "type": row["type"],
                "demand_before_lps": before,
                "demand_after_lps": after,
                "percent_change": f"{((after - before) / before * 100):+.1f}%"
                if before and after is not None
                else None,
                "applied_factor": _f(row["applied_factor"]),
                "computed_factor": _f(row["computed_factor"]),
                # None in calibrations from before F6: unknown (not assumed)
                "was_clamped": row["was_clamped"],
                "lon": _f(row["lon"]),
                "lat": _f(row["lat"]),
            }
        )
    return nodes


def detail(db: Session, calibration_id: int) -> dict[str, Any]:
    """Candidate against the active model: metrics, factors, nodes, outdated and approvable (F6)."""
    from api.services.analytics.roughness_runs import base_problem
    from api.tasks.calibration import (
        APPROVABLE_STATUSES,
        FACTOR_MAX,
        FACTOR_MIN,
        MAE_THRESHOLD_MWC,
        NO_VALIDATION_PHRASE,
        STATUS_BILLING_ONLY,
    )

    cal = (
        db.execute(
            text("""
            SELECT c.*, m.code AS network_code, m.name AS network_name,
                   ue.username AS executed_by_user, ua.username AS approved_by_user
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
            suggestion="Lista disponible en GET /api/v1/calibrations/history",
        )

    nodes = _adjusted_nodes(db, calibration_id, cal["network_id"])
    factors = [n["applied_factor"] for n in nodes if n["applied_factor"] is not None]
    with_value = [n for n in nodes if n["was_clamped"] is not None]
    active = active_sha(cal["network_code"])
    base_sha = cal.get("inp_base_sha256")
    candidate = cal.get("candidate_inp_file")
    stale = bool(base_sha and active and base_sha != active and cal["status"] != "aprobado")
    candidate_exists = documents.exists(candidate)
    approvable = cal["status"] in APPROVABLE_STATUSES and not stale and candidate_exists
    mae_before, mae_after, pairs = _judged_by(cal)
    billing_only = cal["status"] == STATUS_BILLING_ONLY
    roughness_problem = base_problem(cal, active)

    return {
        "id": cal["id"],
        "type": cal["type"],
        "base_calibration_id": cal["base_calibration_id"],
        "network": {"id": cal["network_id"], "code": cal["network_code"], "name": cal["network_name"]},
        "period": f"{cal.get('period_month')}/{cal.get('period_year')}",
        "status": cal["status"],
        "message": status_message(cal["type"], cal["status"]),
        "warning": cal.get("warning"),
        "metrics": {
            "mae_before_mwc": mae_before,
            "mae_after_mwc": mae_after,
            "improvement_mwc": round(mae_before - mae_after, 4)
            if mae_before is not None and mae_after is not None
            else None,
            "mae_criterion_mwc": MAE_THRESHOLD_MWC,
            "validated_pairs": pairs,
            "adjusted_nodes": cal.get("adjusted_nodes"),
            "mean_factor": _f(cal.get("mean_factor")),
        },
        "factors": {
            "range": [FACTOR_MIN, FACTOR_MAX],
            "applied": len(factors),
            "clamped": sum(1 for n in with_value if n["was_clamped"]) if with_value else None,
            "without_clamp_data": len(nodes) - len(with_value),
            "minimum": min(factors) if factors else None,
            "maximum": max(factors) if factors else None,
        },
        "nodes": nodes,
        "nodes_without_location": sum(1 for n in nodes if n["lon"] is None),
        # Compatibility: the 20 with the largest change
        "top_changed_nodes": nodes[:20],
        "model": {
            "active_sha256": active,
            "base_sha256": base_sha,
            "candidate_sha256": cal.get("candidate_sha256"),
            "approved_sha256": cal.get("approved_model_sha256"),
            "candidate_exists": candidate_exists,
            "is_obsolete": stale,
        },
        "can_approve": approvable,
        # E1c: whether a roughness calibration can start from this one, and why not
        "can_calibrate_roughness": roughness_problem is None,
        "roughness_message": roughness_problem,
        "requires_phrase": billing_only,
        "confirmation_phrase": NO_VALIDATION_PHRASE if billing_only else None,
        "backup_inp_file": cal.get("approval_backup_inp_file") or cal.get("previous_inp_file"),
        "task_id": cal.get("task_id"),
        "executed_by_user": cal.get("executed_by_user"),
        "approved_by_user": cal.get("approved_by_user"),
        "approved_at": iso_utc(cal.get("approved_at")),
        "executed_at": iso_utc(cal.get("created_at")),
        "completed_at": iso_utc(cal.get("completed_at")),
    }


def versions(db: Session, network_id: int) -> dict[str, Any]:
    """Active model (SHA-256 and date) and each approval that replaced it (until F11)."""
    network_row = network(db, network_id, None)
    if network_row is None:
        raise DomainError(404, "Red no encontrada")

    from api.tasks.calibration import _get_inp_path, file_sha256

    path = _get_inp_path(network_row["code"])
    active_model = None
    if path and os.path.exists(path):
        active_model = {
            "file": os.path.basename(path),
            "sha256": file_sha256(path),
            "modified_at": datetime.fromtimestamp(os.path.getmtime(path), tz=UTC).isoformat(),
            "size_bytes": os.path.getsize(path),
        }

    rows = (
        db.execute(
            text("""
        SELECT c.id, c.type, c.approved_at, ua.username AS approved_by, c.status,
               c.inp_base_sha256, c.approved_model_sha256,
               c.approval_backup_inp_file,
               c.mae_before, c.mae_after, c.validated_pairs, c.holdout_mae, c.holdout_pairs, c.evaluation,
               c.adjusted_nodes,
               c.confirmation_text, c.period_month, c.period_year
        FROM calibrations c
        LEFT JOIN users ua ON ua.id = c.approved_by
        WHERE c.network_id = :network AND c.approved_at IS NOT NULL
        ORDER BY c.approved_at DESC, c.id DESC
    """),
            {"network": network_row["id"]},
        )
        .mappings()
        .all()
    )
    items = [
        {
            "calibration_id": f["id"],
            "type": f["type"],
            "approved_at": iso_utc(f["approved_at"]),
            "approved_by": f["approved_by"],
            "period": f"{f['period_month']}/{f['period_year']}",
            "previous_sha256": f["inp_base_sha256"],
            "sha256": f["approved_model_sha256"],
            "previous_backup": documents.name_of(f["approval_backup_inp_file"])
            if f["approval_backup_inp_file"]
            else None,
            "field_validated": bool(f["validated_pairs"]),
            "confirmed_without_validation": f["confirmation_text"],
            "mae_before": _judged_by(f)[0],
            "mae_after": _judged_by(f)[1],
            "adjusted_nodes": f["adjusted_nodes"],
            "is_active": bool(active_model and f["approved_model_sha256"] == active_model["sha256"]),
        }
        for f in rows
    ]
    return {
        "network": {"id": network_row["id"], "code": network_row["code"], "name": network_row["name"]},
        "active_model": active_model,
        "active_since_calibration": next((v["calibration_id"] for v in items if v["is_active"]), None),
        "versions": items,
        "note": (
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
    password: str,
) -> dict[str, Any]:
    """Promotes the candidate to active model and enqueues the interactive re-simulation.

    E0a: it asks for the password again before touching the model (403, or 429 after 5 failures).
    The rejections of ``approve_calibration`` (404, 409, 422) are returned with their code. If
    the broker does not answer, the approval is already recorded and ``simulation_task_id`` is
    None.
    """
    from api.services.signature import reauthenticate
    from api.tasks.calibration import ApprovalError, approve_calibration

    reauthenticate(db, user["id"], password, action="la aprobación de la calibración")
    try:
        result: dict[str, Any] = approve_calibration(
            db,
            calibration_id,
            user["id"],
            confirm_without_validation=confirm_without_validation,
            confirmation_text=confirmation_text,
        )
    except ApprovalError as e:
        db.rollback()
        raise DomainError(e.http_status, str(e)) from e

    try:
        network_id = db.execute(
            text("SELECT network_id FROM calibrations WHERE id = :id"), {"id": calibration_id}
        ).scalar_one()
        result["simulation_task_id"] = enqueue(
            db,
            "tasks.simulation_tasks.simulate_network_interactive",
            kind="simulacion",
            reference_id=network_id,
            network_id=network_id,
            args=[network_id],
        )
    except Exception as exc:  # broker down: the approval is already recorded
        logger.warning("No se pudo encolar la re-simulación tras aprobar %s: %s", calibration_id, exc, exc_info=True)
        result["simulation_task_id"] = None
    logger.info("Calibración %d aprobada por %s", calibration_id, user.get("username"))
    return result
