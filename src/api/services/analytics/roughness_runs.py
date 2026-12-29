# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Roughness calibrations (E1c) in the database: request, run and reading of the groups.

A roughness calibration starts from a finished demand calibration and is **another** row of `calibrations`, with
its own candidate. The row is created with the request, so the database itself refuses a second one while the first
runs. The active model is only read: the candidate becomes active with the approval of
``tasks/calibration.approve_calibration``, the same as a demand one.

The candidate is judged with the holdout measurements: it has to beat both the active model and the demand
candidate by more than the noise of the gauges explains. One that does not is stored and shown the same way, with
status ``pechoso``, which cannot be approved.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.services import documents
from api.services.analytics.roughness import (
    SPLIT_SEED,
    Consumption,
    PipeGroup,
    Result,
    RoughnessUnavailable,
    Split,
    apply_factors,
    calibrate,
    fit_consumption,
    group_pipes,
    mean_errors,
    only,
    required_improvement,
    split_points,
)
from api.services.analytics.rules import RoughnessRules, RuleUnavailable, roughness_rules
from core.tracked_task import enqueue

logger = logging.getLogger(__name__)

TASK_NAME = "api.tasks.calibration.run_roughness_pipeline"
TASK_KIND = "calibracion_rugosidad"
DEMAND, ROUGHNESS = "demanda", "rugosidad"

RUNNING_MESSAGE = "Ya hay una calibración de rugosidad en curso para esta red. Espere a que termine"
STALE_MESSAGE = "El modelo activo cambió desde esta calibración de demanda. Calibre la demanda de nuevo"

Progress = Callable[[int, str, str], None]
OpenSession = Callable[[], AbstractContextManager[Session]]
Errors = dict[str, dict[str, float]]


# ─── Request ────────────────────────────────────────────────────────────────


def base_problem(base: Any, active_sha256: str | None) -> str | None:
    """Why a roughness calibration cannot start from ``base`` (a row of `calibrations`), or None if it can."""
    if base["type"] != DEMAND:
        return "La rugosidad se calibra sobre una calibración de demanda, no sobre otra de rugosidad"
    if base["status"] == "ejecutando":
        return "La calibración de demanda todavía no termina"
    if base["status"] not in ("pendiente_aprobacion", "calibrado_solo_facturacion", "aprobado"):
        return "La calibración de demanda no dejó un candidato que se pueda usar"
    # An approved one is usable while it still is the active model; the others, while the model they started from is
    built_on = base["approved_model_sha256"] if base["status"] == "aprobado" else base["inp_base_sha256"]
    if not active_sha256 or built_on != active_sha256:
        return STALE_MESSAGE
    if not documents.exists(base["candidate_inp_file"]):
        return "El archivo del candidato de demanda ya no existe en el servidor"
    return None


def request_run(db: Session, base_id: int, user_id: int) -> dict[str, Any]:
    """Creates the calibration and enqueues it. 404 without the base; 409 if it is no use or one is already running."""
    from api.services.calibration import active_sha
    from api.services.model_versions import ModelStore

    base = (
        db.execute(
            text("""
        SELECT c.*, r.code AS network_code FROM calibrations c JOIN networks r ON r.id = c.network_id WHERE c.id = :id
    """),
            {"id": base_id},
        )
        .mappings()
        .first()
    )
    if base is None:
        raise DomainError(404, f"Calibración con id={base_id} no encontrada", error_code="CALIBRATION_NOT_FOUND")
    network_id = base["network_id"]
    active = active_sha(base["network_code"])
    if problem := base_problem(base, active):
        raise DomainError(409, problem, error_code="ROUGHNESS_BASE_NOT_USABLE")

    # Two requests at the same time: the second one waits here and finds the calibration of the first
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:kind), :network)"), {"kind": TASK_KIND, "network": network_id}
    )
    if db.execute(
        text("SELECT 1 FROM calibrations WHERE network_id = :n AND type = :type AND status = 'ejecutando'"),
        {"n": network_id, "type": ROUGHNESS},
    ).first():
        raise DomainError(409, RUNNING_MESSAGE, error_code="ROUGHNESS_RUNNING")

    version = ModelStore(db).active_version(network_id)
    calibration_id: int = db.execute(text("SELECT nextval('calibrations_id_seq')")).scalar_one()

    def create(task_id: str) -> None:
        db.execute(
            text("""
            INSERT INTO calibrations (id, network_id, period_month, period_year, status, type, base_calibration_id,
                                      adjusted_nodes, previous_inp_file, inp_base_sha256, executed_by, task_id)
            VALUES (:id, :network, :month, :year, 'ejecutando', :type, :base, NULL, :previous, :sha, :user, :task)
        """),
            {
                "id": calibration_id,
                "network": network_id,
                "month": base["period_month"],
                "year": base["period_year"],
                "type": ROUGHNESS,
                "base": base_id,
                "previous": documents.ref(version.object_key) if version else None,
                "sha": active,
                "user": user_id,
                "task": task_id,
            },
        )

    task_id = enqueue(
        db,
        TASK_NAME,
        kind=TASK_KIND,
        reference_id=calibration_id,
        network_id=network_id,
        kwargs={"calibration_id": calibration_id},
        before_send=create,
    )
    logger.info("[RUGOSIDAD] calibración=%s base=%s red=%s encolada", calibration_id, base_id, network_id)
    return {"task_id": task_id, "calibration_id": calibration_id, "message": "Calibración de rugosidad encolada"}


# ─── Run ────────────────────────────────────────────────────────────────────


def _outcome(calibration_id: int, status: str, warning: str | None) -> dict[str, Any]:
    from api.services.calibration import status_message

    message = status_message(ROUGHNESS, status)
    return {
        "estado": status,
        "calibracion_id": calibration_id,
        "requiere_aprobacion": status == "pendiente_aprobacion",
        "advertencia": warning,
        "mensaje": warning if status == "error" and warning else message,
    }


def run(calibration_id: int, open_session: OpenSession, progress: Progress) -> dict[str, Any]:
    """
    Runs a requested calibration and stores its result; if it cannot, it stores the reason.

    One that already finished is not repeated: a redelivered task returns what is stored. The database is not kept
    busy during the calculation: it is read before and written after, each in its own transaction of ``open_session``.
    """
    with open_session() as db:
        row = (
            db.execute(
                text("""
            SELECT c.id, c.network_id, c.status, c.warning, c.inp_base_sha256, r.code,
                   b.candidate_inp_file, b.candidate_sha256
              FROM calibrations c
              JOIN calibrations b ON b.id = c.base_calibration_id
              JOIN networks r ON r.id = c.network_id
             WHERE c.id = :id AND c.type = :type
        """),
                {"id": calibration_id, "type": ROUGHNESS},
            )
            .mappings()
            .first()
        )
    if row is None:
        raise ValueError(f"Calibración de rugosidad no encontrada ({calibration_id})")
    if row["status"] != "ejecutando":
        return _outcome(calibration_id, row["status"], row["warning"])
    try:
        return _calculate_and_save(row, open_session, progress)
    except (RoughnessUnavailable, RuleUnavailable) as exc:
        reason = str(exc)
    except Exception as exc:  # also the soft time limit of Celery
        logger.exception("[RUGOSIDAD] calibración=%s", calibration_id)
        reason = f"La calibración de rugosidad falló y no dejó candidato ({type(exc).__name__})."
    logger.warning("[RUGOSIDAD] calibración=%s sin resultado: %s", calibration_id, reason)
    with open_session() as db:
        db.execute(
            text("""
            UPDATE calibrations SET status = 'error', warning = :reason, completed_at = NOW()
             WHERE id = :id AND status = 'ejecutando'
        """),
            {"id": calibration_id, "reason": reason},
        )
    return _outcome(calibration_id, "error", reason)


def _calculate_and_save(row: Any, open_session: OpenSession, progress: Progress) -> dict[str, Any]:
    import wntr

    from api.tasks.active_model import active_path
    from api.tasks.calibration import _get_pressure_measurements, calibration_candidate_path, file_sha256

    calibration_id, network_id = row["id"], row["network_id"]
    progress(5, "lectura", "Leyendo las mediciones y los modelos")
    with open_session() as db:
        rules = roughness_rules(db)
        measurements = _get_pressure_measurements(db, network_id, only_measured=True)
        attributes = {
            r.id: (r.material, r.installation_year)
            for r in db.execute(
                text("SELECT id, material, installation_year FROM pipes WHERE network_id = :n AND type = 'pipe'"),
                {"n": network_id},
            )
        }
    active_file = str(active_path(row["code"]))
    if not os.path.isfile(active_file) or file_sha256(active_file) != row["inp_base_sha256"]:
        raise RoughnessUnavailable(f"{STALE_MESSAGE}.")
    content = documents.read(row["candidate_inp_file"])
    if documents.sha256_bytes(content) != row["candidate_sha256"]:
        raise RoughnessUnavailable("El candidato de demanda no coincide con su huella registrada. No se calibró.")

    with tempfile.TemporaryDirectory(prefix="aq_rough_run_") as directory:
        base_file = os.path.join(directory, "base.inp")
        with open(base_file, "wb") as f:
            f.write(content)
        wn = wntr.network.WaterNetworkModel(base_file)
        formula = str(wn.options.hydraulic.headloss).upper()
        if formula != "H-W":
            raise RoughnessUnavailable(
                f"El modelo calcula las pérdidas con {FORMULAS.get(formula, formula)} y esta calibración solo sirve "
                "para Hazen-Williams. No se calibró."
            )
        junctions = set(wn.junction_name_list)
        usable = {pair: value for pair, value in measurements.items() if pair[0] in junctions}
        split = split_points(node for node, _ in usable)
        groups = group_pipes(wn, attributes, rules.limits)
        if not groups:
            raise RoughnessUnavailable("El modelo no tiene tuberías que se puedan calibrar.")

        progress(15, "ajuste", "Ajustando la rugosidad por grupos")
        fit, holdout = only(usable, split.fit), only(usable, split.holdout)
        result = calibrate(
            base_file,
            groups,
            fit,
            rules.limits,
            rules.noise_mwc,
            progress=lambda share: progress(15 + int(65 * share), "ajuste", "Ajustando la rugosidad por grupos"),
        )

        progress(85, "validacion", "Comparando con las mediciones reservadas")
        apply_factors(wn, result.groups, rules.limits)
        candidate_file = calibration_candidate_path(row["code"], calibration_id)
        wntr.network.write_inpfile(wn, candidate_file)
        del wn
        errors: Errors = {}
        for model, path in (("active", active_file), ("demand", base_file), ("roughness", candidate_file)):
            found = mean_errors(path, fit, holdout)
            if found is None:
                raise RoughnessUnavailable(
                    f"EPANET no logra resolver {MODEL_LABELS[model]} en las 24 horas: no hay con qué comparar."
                )
            errors[model] = {"fit": round(found[0], 4), "holdout": round(found[1], 4)}
        status, warning = judge(errors, result, rules, split)
        consumption = None
        if status == "pendiente_aprobacion":  # the only one the engineer can approve
            progress(90, "validacion", "Comprobando si un consumo distinto explica lo mismo")
            consumption = fit_consumption(base_file, fit, holdout, rules.noise_mwc)
            notice = consumption_notice(errors, consumption, rules, split)
            warning = " ".join(n for n in (notice, warning) if n) or None

    evaluation = {
        "errors": errors,
        "fit_points": list(split.fit),
        "holdout_points": list(split.holdout),
        "fit_pairs": len(fit),
        "seed": SPLIT_SEED,
        "noise_mwc": rules.noise_mwc,
        "required_improvement_mwc": round(required_improvement(rules.noise_mwc, len(split.holdout)), 4),
        "rules": rules.used,
        "runs": result.runs,
        "failed_runs": result.failed_runs,
        "seconds": result.seconds,
        "stopped_by_budget": result.stopped_by_budget,
        "consumption": consumption and {"factor": consumption.factor, "holdout_mae_mwc": consumption.holdout_mae},
    }
    progress(95, "guardado", "Guardando el candidato")
    return _save(row, open_session, status, warning, result, evaluation, candidate_file, len(holdout))


FORMULAS = {"D-W": "Darcy-Weisbach", "C-M": "Chezy-Manning"}
MODEL_LABELS = {
    "active": "el modelo activo",
    "demand": "el candidato de demanda",
    "roughness": "el candidato de rugosidad",
}


def _mwc(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def judge(errors: Errors, result: Result, rules: RoughnessRules, split: Split) -> tuple[str, str | None]:
    """Status and warning of the candidate. Only the holdout measurements decide."""
    from api.tasks.calibration import MAE_THRESHOLD_MWC

    candidate = errors["roughness"]["holdout"]
    reference = min(errors["active"]["holdout"], errors["demand"]["holdout"])
    improvement = reference - candidate
    needed = required_improvement(rules.noise_mwc, len(split.holdout))
    notes = []
    status = "pechoso"
    if not any(g.is_identifiable for g in result.groups):
        notes.append(
            "Con estos puntos de medición no se puede calibrar ningún grupo: ninguno mueve la presión más que el ruido "
            "del manómetro. Mida con caudal alto (por ejemplo, abriendo un hidrante) o en más puntos."
        )
    elif improvement <= 0:
        notes.append(
            f"No mejora en las mediciones reservadas: el error pasa de {_mwc(reference)} a {_mwc(candidate)} mca."
        )
    elif improvement <= needed:
        notes.append(
            f"Mejora {_mwc(improvement)} mca en las mediciones reservadas, pero el ruido de los manómetros puede "
            f"explicar hasta {_mwc(needed)} mca: no se puede afirmar que sea mejor."
        )
    elif candidate >= MAE_THRESHOLD_MWC:
        notes.append(
            f"Mejora, pero el error en las mediciones reservadas es de {_mwc(candidate)} mca y el "
            f"criterio pide menos de {_mwc(MAE_THRESHOLD_MWC)}."
        )
    else:
        status = "pendiente_aprobacion"
    at_limit = sum(g.is_at_limit for g in result.groups)
    if at_limit:
        notes.append(
            f"{at_limit} {'grupo quedó' if at_limit == 1 else 'grupos quedaron'} en el límite permitido: suele indicar un "
            "dato malo o una válvula cerrada, no rugosidad."
        )
    if result.stopped_by_budget:
        notes.append("Se agotó el tiempo de búsqueda: se usó la mejor combinación encontrada hasta ese momento.")
    return status, " ".join(notes) or None


def consumption_notice(
    errors: Errors, consumption: Consumption | None, rules: RoughnessRules, split: Split
) -> str | None:
    """
    Notice when a different consumption, with the pipes as they were, explains the holdout as well as the roughness.

    It does not change the status: a network that aged evenly gives the same, and pressures cannot tell them apart.
    """
    if consumption is None:
        return (
            "No se pudo comprobar si un consumo distinto explica las mismas presiones: revise las pérdidas de agua "
            "antes de aprobar."
        )
    needed = required_improvement(rules.noise_mwc, len(split.holdout))
    reference = min(errors["active"]["holdout"], errors["demand"]["holdout"])
    if reference - consumption.holdout_mae <= needed:
        return None  # the consumption does not explain it
    if consumption.holdout_mae - errors["roughness"]["holdout"] > needed:
        return None  # the roughness explains it better than the noise allows
    percent = round(abs(consumption.factor - 1) * 100)
    more = consumption.factor > 1
    return (
        f"Puede no ser rugosidad: un consumo {percent} % {'mayor' if more else 'menor'}, sin cambiar ninguna tubería, "
        f"explica igual de bien las presiones reservadas (error de {_mwc(consumption.holdout_mae)} mca). "
        + (
            "La facturación no incluye las fugas ni el agua no medida: revise el balance de agua antes de aprobar."
            if more
            else "Revise las demandas del modelo antes de aprobar."
        )
    )


def _save(
    row: Any,
    open_session: OpenSession,
    status: str,
    warning: str | None,
    result: Result,
    evaluation: dict[str, Any],
    candidate_file: str,
    holdout_pairs: int,
) -> dict[str, Any]:
    from api.tasks.calibration import candidate_key, file_sha256

    calibration_id = row["id"]
    errors = evaluation["errors"]
    with open_session() as db:
        # Two workers with the same task: the second one waits here and finds it finished
        current = db.execute(
            text("SELECT status, warning FROM calibrations WHERE id = :id FOR UPDATE"), {"id": calibration_id}
        ).one()
        if current.status != "ejecutando":
            return _outcome(calibration_id, current.status, current.warning)
        reference = documents.save_file(
            candidate_file, candidate_key(row["code"], calibration_id), content_type="text/plain"
        )
        db.execute(
            text("""
            UPDATE calibrations SET
                status = :status, warning = :warning, completed_at = NOW(),
                mae_before = :mae_before, mae_after = :mae_after, validated_pairs = :fit_pairs,
                holdout_mae = :holdout_mae, holdout_pairs = :holdout_pairs, evaluation = CAST(:evaluation AS jsonb),
                candidate_inp_file = :candidate, candidate_sha256 = :sha
             WHERE id = :id
        """),
            {
                "id": calibration_id,
                "status": status,
                "warning": warning,
                "mae_before": errors["active"]["fit"],
                "mae_after": errors["roughness"]["fit"],
                "fit_pairs": evaluation["fit_pairs"],
                "holdout_mae": errors["roughness"]["holdout"],
                "holdout_pairs": holdout_pairs,
                "evaluation": json.dumps(evaluation),
                "candidate": reference,
                "sha": file_sha256(candidate_file),
            },
        )
        db.execute(
            text("""
            INSERT INTO calibration_roughness_groups (
                calibration_id, network_id, name, material, decade, min_diameter_mm, max_diameter_mm, pipe_count,
                length_m, min_factor, max_factor, factor, sensitivity_mwc, is_identifiable, is_at_limit, note)
            VALUES (:calibration, :network, :name, :material, :decade, :min_diameter_mm, :max_diameter_mm, :pipe_count,
                    :length_m, :min_factor, :max_factor, :factor, :sensitivity_mwc, :is_identifiable, :is_at_limit,
                    :note)
        """),
            [_group_row(g) | {"calibration": calibration_id, "network": row["network_id"]} for g in result.groups],
        )
    logger.info(
        "[RUGOSIDAD] calibración=%s estado=%s reservadas=%.3f mca grupos=%d simulaciones=%d t=%.1fs",
        calibration_id,
        status,
        errors["roughness"]["holdout"],
        len(result.groups),
        result.runs,
        result.seconds,
    )
    return _outcome(calibration_id, status, warning)


def _group_row(group: PipeGroup) -> dict[str, Any]:
    fields = (
        "name", "material", "decade", "min_diameter_mm", "max_diameter_mm", "length_m", "min_factor", "max_factor",
        "factor", "sensitivity_mwc", "is_identifiable", "is_at_limit", "note",
    )  # fmt: skip
    return {f: getattr(group, f) for f in fields} | {"pipe_count": len(group.pipes)}


# ─── Reading ────────────────────────────────────────────────────────────────


def groups_of(db: Session, calibration_id: int) -> dict[str, Any]:
    """Groups of a roughness calibration and the error of the three models, also when it does not improve."""
    from api.services.calibration import status_message

    row = (
        db.execute(
            text("""
        SELECT id, type, base_calibration_id, status, warning, holdout_pairs, validated_pairs, evaluation
          FROM calibrations WHERE id = :id
    """),
            {"id": calibration_id},
        )
        .mappings()
        .first()
    )
    if row is None or row["type"] != ROUGHNESS:
        raise DomainError(
            404,
            f"Calibración con id={calibration_id} no encontrada"
            if row is None
            else f"La calibración {calibration_id} es de demanda: no tiene grupos de rugosidad",
            error_code="CALIBRATION_NOT_FOUND" if row is None else "CALIBRATION_WITHOUT_GROUPS",
        )
    evaluation = row["evaluation"] or {}
    errors = evaluation.get("errors", {})

    def side(name: str, points: list[str], pairs: int | None) -> dict[str, Any] | None:
        if not errors:
            return None
        return {
            "points": len(points),
            "pairs": pairs,
            **{f"{model}_mae_mwc": errors[model][name] for model in ("active", "demand", "roughness")},
        }

    groups = (
        db.execute(
            text("""
        SELECT name, material, decade, min_diameter_mm::float8, max_diameter_mm::float8, pipe_count, length_m::float8,
               min_factor::float8, max_factor::float8, factor::float8, sensitivity_mwc::float8, is_identifiable,
               is_at_limit, note
          FROM calibration_roughness_groups WHERE calibration_id = :id ORDER BY id
    """),
            {"id": calibration_id},
        )
        .mappings()
        .all()
    )
    return {
        "calibration_id": row["id"],
        "base_calibration_id": row["base_calibration_id"],
        "status": row["status"],
        "message": status_message(ROUGHNESS, row["status"]),
        "warning": row["warning"],
        "fit": side("fit", evaluation.get("fit_points", []), row["validated_pairs"]),
        "holdout": side("holdout", evaluation.get("holdout_points", []), row["holdout_pairs"]),
        "holdout_points": evaluation.get("holdout_points", []),
        "seed": evaluation.get("seed"),
        "noise_mwc": evaluation.get("noise_mwc"),
        "required_improvement_mwc": evaluation.get("required_improvement_mwc"),
        "groups": [dict(g) for g in groups],
    }
