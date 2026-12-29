# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Automatic calibration pipeline - phase 3B
5 stages: ingestion → spatial assignment → aggregation → WNTR → MAE validation

Week 2: the pipeline NEVER modifies the active model. It generates a candidate that F11 uploads to
the object storage (``calibrados/<code>/calibrado_<id>.inp``) and that is only promoted with
approve_calibration() (POST /api/v1/calibrations/{id}/approve), as a new version of the
``ModelStore``.

Corrections applied in v1.0.1:
- WNTR 1.x: demand_timeseries_list[0].base_value (public, NOT _base_value)
- WNTR 1.x saving: wn.write_inpfile(path) (NOT wn.network.write_inpfile)
- Limited factor: max(0.3, min(factor, 3.0))
- F11: the previous model stays in the ModelStore's history (there is no separate copy)
- SQL: INTERVAL '7 days' (single quote, NOT double)
- SQLAlchemy: always text() + parameter dict
"""

import calendar
import io
import logging
import os
import tempfile
from functools import partial

import pandas as pd
from celery import shared_task
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core import rls
from api.core.database import task_session
from api.services import documents
from api.services.analytics import roughness_runs
from api.services.model_versions import ModelStore, PromotionConflict, model_key
from api.services.storage import storage
from api.tasks.active_model import active_path
from api.tasks.progress import report

logger = logging.getLogger(__name__)

# F11: the candidate is written in a local work folder of the worker and uploaded to the object storage; the API reads
# it from there when approving (no shared volume).
CALIBRATION_WORK_DIR = os.getenv("CALIBRACION_TRABAJO_DIR", os.path.join(tempfile.gettempdir(), "aquality_calibracion"))


# ─── Celery entry point ───────────────────────────────────────────────────────


@shared_task(name="api.tasks.calibration.run_calibration_pipeline", bind=True)
def run_calibration_pipeline(
    self,
    temp_path: str,
    network_id: int,
    network_code: str,
    user_id: int,
) -> dict:
    """
    Full automatic calibration pipeline.

    Args:
        temp_path: Path of the temporary CSV stored by the router.
        network_id: ID of the network in the database.
        network_code: Code of the network (e.g. 'cerete').
        user_id: ID of the user who started the calibration.

    Returns:
        dict with the status, the calibration's id, the adjusted nodes and the MAE before and after.
    """
    with task_session() as db:
        calibration_id: int | None = None
        # F3: with task_acks_late, Celery redelivers the task if the worker dies. The task_id ties the task to ONE
        # calibration: a redelivery reuses its row (no duplicates) and, if it had already finished, it is not repeated.
        task_id: str | None = getattr(self.request, "id", None)

        try:
            if task_id:
                previous = db.execute(
                    text("SELECT id, status FROM calibrations WHERE task_id = :t"), {"t": task_id}
                ).fetchone()
                if previous and previous[1] not in ("ejecutando", "error"):
                    logger.info("[CAL] La tarea %s ya terminó (calibración %s, %s)", task_id, previous[0], previous[1])
                    return {
                        "estado": previous[1],
                        "calibracion_id": previous[0],
                        "requiere_aprobacion": previous[1] in APPROVABLE_STATUSES,
                        "mensaje": "Esta calibración ya había terminado; no se repite.",
                    }

            # =============================================================================
            # STAGE 1 — CSV ingestion and validation
            # =============================================================================
            logger.info("[CAL] Etapa 1: Leyendo CSV %s", temp_path)

            report(self, 10, "archivo", "Leyendo el archivo de consumos")
            df = pd.read_csv(io.BytesIO(documents.read(temp_path)), encoding="utf-8", sep=",", decimal=".")

            required = ["conexion_id", "periodo_mes", "periodo_ano", "consumo_m3"]
            for col in required:
                if col not in df.columns:
                    raise ValueError(f"Falta columna obligatoria: {col}")

            df = df.dropna(subset=["consumo_m3"])
            df = df[df["consumo_m3"] >= 0].copy()

            if df.empty:
                return {"estado": "error", "mensaje": "CSV sin filas válidas (consumo_m3 nulo o negativo)"}

            period_month = int(df["periodo_mes"].iloc[0])
            period_year = int(df["periodo_ano"].iloc[0])
            logger.info("[CAL] %d registros válidos — periodo %d/%d", len(df), period_month, period_year)

            # =============================================================================
            # STAGE 2 — Spatial assignment (ST_DWithin 100 m)
            # =============================================================================
            logger.info("[CAL] Etapa 2: Asignación espacial")

            if "latitud" in df.columns and "longitud" in df.columns:
                report(self, 30, "asignacion", "Asignando los consumos a los nudos")
                df = _assign_nodes_spatially(db, df, network_id)
            else:
                logger.warning("[CAL] CSV sin coordenadas — asignación espacial omitida")
                df["nodo_epanet_id"] = None

            assigned = df["nodo_epanet_id"].notna().sum()
            total = len(df)
            logger.info("[CAL] Conexiones asignadas: %d/%d", assigned, total)

            if assigned == 0:
                return {
                    "estado": "error",
                    "mensaje": "Ninguna conexión pudo asignarse a un nodo. Incluye columnas latitud/longitud en el CSV.",
                }

            # =============================================================================
            # STAGE 3 — Aggregation of demands per node
            # =============================================================================
            logger.info("[CAL] Etapa 3: Agregando consumos por nodo")

            report(self, 45, "demanda", "Agregando la demanda por nudo")
            node_demands = _add_demands_by_node(db, df, network_id, period_month, period_year)

            if not node_demands:
                return {"estado": "error", "mensaje": "No se pudieron calcular demandas por nodo"}

            logger.info("[CAL] Demandas calculadas para %d nodos", len(node_demands))

            # =============================================================================
            # STAGE 4 — Adjustment of the WNTR model
            # =============================================================================
            logger.info("[CAL] Etapa 4: Ajustando modelo WNTR")

            inp_path = _get_inp_path(network_code)
            if not inp_path or not os.path.exists(inp_path):
                return {
                    "estado": "error",
                    "mensaje": f"La red '{network_code}' no tiene modelo activo en el repositorio de modelos",
                }

            # 7.5-hardening: transactional lock per network (one candidate at a time).
            db.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"),
                {"mun": network_code},
            )
            base_sha = file_sha256(inp_path)
            # F13: the key of the active model depends on the organization (org/<id>/modelos/…)
            base_version = ModelStore(db).active_version(network_code)
            base_key = (
                base_version.object_key
                if base_version is not None and base_version.sha256 == base_sha
                else model_key(base_sha)
            )

            # Week 2: the calibration NEVER modifies red_activa.inp. The calibration is recorded and a CANDIDATE is
            # written that only a human promotes with POST /api/v1/calibrations/{id}/approve.
            calibration_id = db.execute(
                text("""
                    INSERT INTO calibrations (
                        network_id, period_month, period_year, status,
                        previous_inp_file, inp_base_sha256, executed_by, task_id
                    ) VALUES (:mun, :mes, :ano, 'ejecutando', :is_active, :sha, :usr, :tid)
                    ON CONFLICT (task_id) WHERE task_id IS NOT NULL DO UPDATE SET
                        status = 'ejecutando', completed_at = NULL,
                        previous_inp_file = EXCLUDED.previous_inp_file,
                        inp_base_sha256 = EXCLUDED.inp_base_sha256
                    RETURNING id
                """),
                {
                    "mun": network_id,
                    "mes": period_month,
                    "ano": period_year,
                    "is_active": documents.ref(base_key),
                    "sha": base_sha,
                    "usr": user_id,
                    "tid": task_id,
                },
            ).scalar_one()
            db.commit()

            candidate_path = calibration_candidate_path(network_code, calibration_id)
            report(self, 60, "ajuste", "Ajustando el modelo y simulando 24 h")
            wn, adjustments = _adjust_wntr_model(inp_path, node_demands, candidate_path)

            if wn is None:
                db.execute(
                    text("UPDATE calibrations SET status='error', completed_at=NOW() WHERE id=:id"),
                    {"id": calibration_id},
                )
                db.commit()
                return {
                    "estado": "error",
                    "calibracion_id": calibration_id,
                    "mensaje": "Error ajustando modelo WNTR. Ver logs.",
                }

            logger.info("[CAL] %d nodos ajustados en el candidato %s", len(adjustments), candidate_path)

            # =============================================================================
            # STAGE 5 — Validation against measurements and recording (without promoting)
            # =============================================================================
            report(self, 85, "validacion", "Validando y guardando el candidato")
            result = _validate_and_save(
                db=db,
                calibration_id=calibration_id,
                wn=wn,
                adjustments=adjustments,
                active_path=inp_path,
                candidate_path=candidate_path,
                network_id=network_id,
            )

            _delete_csv(temp_path)

            return result

        except Exception as exc:
            db.rollback()
            logger.error("[CAL ERROR] %s", exc, exc_info=True)
            if calibration_id is not None:
                db.execute(
                    text("UPDATE calibrations SET status='error', completed_at=NOW() WHERE id=:id"),
                    {"id": calibration_id},
                )
                db.commit()
            return {"estado": "error", "calibracion_id": calibration_id, "mensaje": str(exc)}


@shared_task(name="api.tasks.calibration.run_roughness_pipeline", bind=True)
def run_roughness_pipeline(self, calibration_id: int) -> dict:
    """E1c: roughness by groups on a demand candidate, only in the context of the organization that owns it."""
    if rls.current_organization() is None:
        raise PermissionError("La calibración de rugosidad solo corre en el contexto de su organización")
    return roughness_runs.run(calibration_id, task_session, partial(report, self))


# ─── Funciones auxiliares ─────────────────────────────────────────────────────


def _assign_nodes_spatially(db: Session, df: pd.DataFrame, network_id: int) -> pd.DataFrame:
    """Stage 2: assigns to nodo_epanet_id the nearest node (≤100 m) through ST_DWithin."""
    df = df.copy()
    df["nodo_epanet_id"] = None

    query = text(
        """
        SELECT id,
               ST_Distance(
                   geom::geography,
                   ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
               ) AS distance_m
        FROM nodes
        WHERE network_id = :mun_id
          AND geom IS NOT NULL
          AND ST_DWithin(
              geom::geography,
              ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
              100
          )
        ORDER BY distance_m
        LIMIT 1
        """
    )

    for idx, row in df.iterrows():
        if pd.isna(row.get("latitud")) or pd.isna(row.get("longitud")):
            continue
        result = db.execute(
            query,
            {
                "lon": float(row["longitud"]),
                "lat": float(row["latitud"]),
                "mun_id": network_id,
            },
        ).fetchone()
        if result:
            df.at[idx, "nodo_epanet_id"] = result[0]

    return df


def _add_demands_by_node(
    db: Session,
    df: pd.DataFrame,
    network_id: int,
    month: int,
    year: int,
) -> dict[str, float]:
    """
    Stage 3: groups consumption by node and converts it to L/s.
    Formula: SUM(consumo_m3) * 1000 / seconds in the month
    It also stores the data in billing_data for traceability.
    """
    _, days_in_month = calendar.monthrange(year, month)
    seconds_in_month = days_in_month * 24 * 3600

    df_with_node = df[df["nodo_epanet_id"].notna()].copy()
    grouped = df_with_node.groupby("nodo_epanet_id")["consumo_m3"].sum()

    demands: dict[str, float] = {}

    for node_id, total_m3 in grouped.items():
        if total_m3 <= 0:
            continue
        demand_lps = (float(total_m3) * 1000.0) / seconds_in_month
        demands[str(node_id)] = demand_lps

        # Store in the database for traceability (upsert)
        try:
            db.execute(
                text(
                    """
                    INSERT INTO billing_data
                        (network_id, connection_id, period_month, period_year,
                         consumption_m3, epanet_node_id, source)
                    VALUES (:mun_id, :conn_id, :mes, :ano, :m3, :node_id, 'pipeline_calibracion')
                    ON CONFLICT (network_id, connection_id, period_year, period_month)
                    DO UPDATE SET
                        consumption_m3     = EXCLUDED.consumption_m3,
                        epanet_node_id = EXCLUDED.epanet_node_id
                    """
                ),
                {
                    "mun_id": network_id,
                    "conn_id": f"AGR_{node_id}_{month}_{year}",
                    "mes": month,
                    "ano": year,
                    "m3": float(total_m3),
                    "node_id": str(node_id),
                },
            )
        except Exception as exc:
            logger.warning("[CAL] No se pudo insertar datos_facturacion para nodo %s: %s", node_id, exc, exc_info=True)
            db.rollback()

    db.commit()
    return demands


def _delete_csv(temp_path: str) -> None:
    """Deletes the billing CSV already read (temporary object of the storage or a file from before F11)."""
    key = documents.key_for(temp_path) if documents.is_reference(temp_path) else None
    if key:
        storage().delete(key)
    elif os.path.exists(temp_path):
        os.remove(temp_path)
    logger.info("[CAL] CSV temporal eliminado: %s", temp_path)


def _get_inp_path(network_code: str) -> str | None:
    """Stage 4a: local path of the network's active model (F11: ``ModelStore``) or None if it has none."""
    path = active_path(network_code)
    return str(path) if path.is_file() else None


def file_sha256(path: str) -> str:
    """SHA-256 of a local file or of a storage reference (``obj:…``)."""
    import hashlib

    if documents.is_reference(path):
        return documents.sha256_bytes(documents.read(path))
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def calibration_candidate_path(network_code: str, calibration_id: int) -> str:
    """Local work path of the candidate (it is uploaded to the storage with `candidate_key`)."""
    folder = os.path.join(CALIBRATION_WORK_DIR, network_code)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"calibrado_{calibration_id}.inp")


def candidate_key(network_code: str, calibration_id: int) -> str:
    """Key of the candidate in the storage: ``calibrados/<code>/calibrado_<id>.inp``."""
    return f"calibrados/{network_code}/calibrado_{calibration_id}.inp"


# WNTR works internally in SI: base demands are in m3/s even if the .inp declares UNITS LPS. Billing is aggregated in
# L/s.
M3S_TO_LPS = 1000.0

# Acceptance criterion against real measurements (mwc)
MAE_THRESHOLD_MWC = 5.0

STATUS_BILLING_ONLY = "calibrado_solo_facturacion"

# Phrase that must be typed to approve a candidate without field validation (F6). The /calibrations screen asks for it
# as it is; the API checks it if it arrives and stores it in calibrations.confirmation_text and in access_logs.
NO_VALIDATION_PHRASE = "Apruebo sin validación de campo"

# Limits of the demand factor (they are not pressure thresholds)
FACTOR_MIN, FACTOR_MAX = 0.3, 3.0


def m3s_to_lps(value_m3s: float) -> float:
    return float(value_m3s) * M3S_TO_LPS


def lps_to_m3s(value_lps: float) -> float:
    return float(value_lps) / M3S_TO_LPS


def _adjust_wntr_model(
    inp_path: str,
    node_demands: dict[str, float],
    output_path: str,
) -> tuple[object | None, list[dict]]:
    """
    Stage 4c: reads the active model, applies demand factors and writes the
    result to `output_path` (the candidate). `inp_path` is only READ.

    CRITICAL RULES (WNTR 1.x):
    - demand_timeseries_list[0].base_value is in m3/s (SI), NOT in L/s.
      It used to be compared directly with the billing's L/s: the factor came out
      ~1000x and was always cut to 3.0 (audit R2).
    - Factor: max(0.3, min(new demand / base demand, 3.0)), both in L/s.
    """
    try:
        import wntr  # noqa: PLC0415
    except ImportError:
        logger.error("[CAL] WNTR no instalado. Ejecutar: pip install -r requirements.txt")
        return None, []

    try:
        wn = wntr.network.WaterNetworkModel(inp_path)
        adjustments: list[dict] = []
        node_names = set(wn.node_name_list)  # the list is rebuilt on every access (O(n²) in large networks)

        for node_id_str, new_demand_lps in node_demands.items():
            if node_id_str not in node_names:
                logger.debug("[CAL] Nodo '%s' no en modelo WNTR. Saltando.", node_id_str)
                continue

            node = wn.get_node(node_id_str)
            if node.node_type != "Junction":
                continue

            tsl = getattr(node, "demand_timeseries_list", None)
            if not tsl or len(tsl) == 0:
                continue

            base_demand_lps = m3s_to_lps(tsl[0].base_value)
            if base_demand_lps == 0.0:
                logger.debug("[CAL] Nodo '%s' demanda_base=0. Saltando.", node_id_str)
                continue

            raw_factor = new_demand_lps / base_demand_lps
            factor = max(FACTOR_MIN, min(raw_factor, FACTOR_MAX))
            adjusted_demand_lps = base_demand_lps * factor

            tsl[0].base_value = lps_to_m3s(adjusted_demand_lps)

            adjustments.append(
                {
                    "nodo_id": node_id_str,
                    "demanda_antes_lps": base_demand_lps,
                    "demanda_despues_lps": adjusted_demand_lps,
                    "factor_calculado": round(raw_factor, 4),
                    "factor_aplicado": round(factor, 4),
                    "fue_limitado": abs(raw_factor - factor) > 1e-6,
                }
            )

        if os.path.abspath(output_path) == os.path.abspath(inp_path):
            raise ValueError("La calibración no puede sobrescribir el modelo activo")
        wntr.network.write_inpfile(wn, output_path)
        logger.info("[CAL] Candidato guardado (%d nodos ajustados): %s", len(adjustments), output_path)
        return wn, adjustments

    except Exception as exc:
        logger.error("[CAL] Error ajustando WNTR: %s", exc, exc_info=True)
        return None, []


def _simulate_pressures(wn) -> pd.DataFrame:
    """Simulates 24 h (hourly results, the model's steps; F25) in a temporary folder. Columns = nodes."""
    import tempfile

    from wntr.sim import EpanetSimulator  # noqa: PLC0415

    from epanet.simulator import adjust_times

    adjust_times(wn, 24)
    with tempfile.TemporaryDirectory(prefix="aq_cal_") as tmpdir:
        results = EpanetSimulator(wn).run_sim(file_prefix=os.path.join(tmpdir, "cal"))
    return results.node["pressure"]


def compute_mae_vs_measurements(
    sim_pressures: pd.DataFrame,
    measurements: dict[tuple[str, int], float],
) -> tuple[float | None, int]:
    """
    MAE (mwc) between simulated and measured pressure, matched by (node, hour of the day).

    Args:
        sim_pressures: WNTR DataFrame: index = seconds from t=0, columns = nodes. (The node used to be
            searched in the index -> it never matched and the MAE stayed None, audit R2.)
        measurements: {(node_id, hour 0-23): measured pressure in mwc}

    Returns:
        (mae, pair_count). mae=None if there are no comparable pairs.
    """
    if not measurements:
        return None, 0
    hours = (sim_pressures.index.to_numpy() // 3600) % 24
    errors = []
    for (node_id, hour), measured in measurements.items():
        if node_id not in sim_pressures.columns:
            continue
        mask = hours == hour
        if not mask.any():
            continue
        simulated = float(sim_pressures.loc[mask, node_id].mean())
        errors.append(abs(simulated - float(measured)))
    if not errors:
        return None, 0
    return sum(errors) / len(errors), len(errors)


STATUS_PENDING = "pendiente_aprobacion"
STATUS_APPROVED = "aprobado"
APPROVABLE_STATUSES = (STATUS_PENDING, STATUS_BILLING_ONLY)


def _validate_and_save(
    db: Session,
    calibration_id: int,
    wn: object,
    adjustments: list[dict],
    active_path: str,
    candidate_path: str,
    network_id: int,
) -> dict:
    """
    Stage 5: compares the candidate with the active model against REAL MEASUREMENTS and
    records the result. It NEVER touches the active model.

    - Without measurements: 'calibrado_solo_facturacion' (can only be approved with
      an explicit confirmation that there is no hydraulic validation).
    - With measurements: 'pendiente_aprobacion' if MAE < 5 mwc and it does not make the
      active model worse; otherwise, 'pechoso' (cannot be approved). The candidate is kept
      for auditing in both cases.
    """
    mae_before: float | None = None
    mae_after: float | None = None
    pair_count = 0
    warning: str | None = None
    status = STATUS_PENDING

    try:
        import wntr  # noqa: PLC0415

        measurements = _get_pressure_measurements(db, network_id)

        if not measurements:
            status = STATUS_BILLING_ONLY
            warning = (
                "Sin mediciones de presión de campo/telemetría: las demandas se "
                "ajustaron con facturación, pero el modelo NO está validado "
                "hidráulicamente. Cargue mediciones para validar."
            )
        else:
            mae_after, pair_count = compute_mae_vs_measurements(_simulate_pressures(wn), measurements)
            wn_active = wntr.network.WaterNetworkModel(active_path)
            mae_before, _ = compute_mae_vs_measurements(_simulate_pressures(wn_active), measurements)

            if mae_after is None:
                status = STATUS_BILLING_ONLY
                warning = (
                    "Las mediciones disponibles no corresponden a nodos del modelo; "
                    "no fue posible validar hidráulicamente."
                )
            else:
                worsens = mae_before is not None and mae_after > mae_before
                if mae_after >= MAE_THRESHOLD_MWC or worsens:
                    status = "pechoso"
                    warning = "El candidato empeora el ajuste o supera 5 mca de MAE: no aprobable."
    except Exception as exc:
        logger.error("[CAL] Error en simulación EPANET: %s", exc, exc_info=True)
        status = "error"
        warning = str(exc)[:500]

    mean_factor = None
    if adjustments:
        mean_factor = round(sum(a["factor_aplicado"] for a in adjustments) / len(adjustments), 4)

    candidate_sha = file_sha256(candidate_path) if os.path.exists(candidate_path) else None
    candidate_ref = None
    if candidate_sha:
        code = db.execute(text("SELECT code FROM networks WHERE id = :m"), {"m": network_id}).scalar_one()
        candidate_ref = documents.save_file(
            candidate_path, candidate_key(code, calibration_id), content_type="text/plain"
        )
    db.execute(
        text("""
            UPDATE calibrations SET
                adjusted_nodes = :nodes, mae_before = :mae_ant, mae_after = :mae_desp,
                mean_factor = :factor, status = :status,
                candidate_inp_file = :cand, validated_pairs = :pares,
                warning = :adv, candidate_sha256 = :cand_sha,
                completed_at = NOW()
            WHERE id = :id
        """),
        {
            "adv": warning,
            "cand_sha": candidate_sha,
            "id": calibration_id,
            "nodes": len(adjustments),
            "mae_ant": round(mae_before, 4) if mae_before is not None else None,
            "mae_desp": round(mae_after, 4) if mae_after is not None else None,
            "factor": mean_factor,
            "status": status,
            "cand": candidate_ref,
            "pares": pair_count,
        },
    )
    # A redelivery (F3) reuses the calibration's row: do not duplicate nodes
    db.execute(text("DELETE FROM adjusted_nodes WHERE calibration_id = :id"), {"id": calibration_id})
    for fit in adjustments:
        db.execute(
            text("""
                INSERT INTO adjusted_nodes (calibration_id, node_id, demand_before,
                                             demand_after, applied_factor,
                                             computed_factor, was_clamped)
                VALUES (:cal_id, :node_id, :ant, :desp, :factor, :calc, :lim)
            """),
            {
                "cal_id": calibration_id,
                "node_id": fit["nodo_id"],
                "ant": fit["demanda_antes_lps"],
                "desp": fit["demanda_despues_lps"],
                "factor": fit["factor_aplicado"],
                "calc": fit.get("factor_calculado"),
                "lim": fit.get("fue_limitado"),
            },
        )
    db.commit()
    logger.info("[CAL COMPLETA] id=%d estado=%s candidato=%s", calibration_id, status, candidate_path)

    return {
        "estado": status,
        "calibracion_id": calibration_id,
        "nodos_ajustados": len(adjustments),
        "mae_antes": mae_before,
        "mae_despues": mae_after,
        "pares_validados": pair_count,
        "archivo_candidato": candidate_path,
        "advertencia": warning,
        "requiere_aprobacion": status in APPROVABLE_STATUSES,
        "mensaje": {
            STATUS_PENDING: "Candidato validado contra mediciones de campo; pendiente de aprobación",
            STATUS_BILLING_ONLY: "Candidato ajustado con facturación, SIN validación hidráulica; pendiente de aprobación",
            "pechoso": "Candidato rechazado: empeora el ajuste o MAE >= 5 mca. El modelo activo no cambió",
        }.get(status, "Error en la simulación del candidato. El modelo activo no cambió"),
    }


class ApprovalError(Exception):
    """Business error when approving (http_status suggested for the router)."""

    def __init__(self, message: str, http_status: int = 400):
        super().__init__(message)
        self.http_status = http_status


def approve_calibration(
    db: Session,
    calibration_id: int,
    user_id: int | None,
    confirm_without_validation: bool = False,
    confirmation_text: str | None = None,
) -> dict:
    """
    Promotes the candidate as a new version of the model (F11: ``ModelStore.promote``).

    Rules:
    - Only 'pendiente_aprobacion' or 'calibrado_solo_facturacion' (the latter requires
      confirm_without_validation=True).
    - The active model must still be the one the candidate was built on (SHA-256); if it changed, the
      candidate is outdated (409). The check and the version change happen with the network's row
      locked, in the same transaction that marks the calibration as approved: two concurrent approvals
      from the same base cannot both win.
    - F6: if `confirmation_text` arrives (the screen always sends it for a candidate without
      validation), it must be `NO_VALIDATION_PHRASE`; it is stored.
    - The previous model is not copied: it stays in the version history.
    """
    row = db.execute(
        text("""
            SELECT c.id, c.status, c.candidate_inp_file, c.inp_base_sha256,
                   m.code, m.id,
                   c.mae_before, c.mae_after, c.validated_pairs,
                   c.candidate_sha256, c.type, c.holdout_mae, c.holdout_pairs,
                   (c.evaluation #>> '{errors,active,holdout}')::float8
            FROM calibrations c JOIN networks m ON m.id = c.network_id
            WHERE c.id = :id
        """),
        {"id": calibration_id},
    ).fetchone()
    if not row:
        raise ApprovalError(f"Calibración {calibration_id} no encontrada", 404)
    _, status, candidate, base_sha, code, network_id, mae_before, mae_after, pairs, candidate_sha = row[:10]
    calibration_type, holdout_mae, holdout_pairs, active_holdout_mae = row[10:]
    if calibration_type == roughness_runs.ROUGHNESS:  # E1c: judged with the holdout, never with what was adjusted
        mae_before, mae_after, pairs = active_holdout_mae, holdout_mae, holdout_pairs

    if status not in APPROVABLE_STATUSES:
        raise ApprovalError(f"La calibración está en estado '{status}' y no se puede aprobar", 409)
    if status == STATUS_BILLING_ONLY and not confirm_without_validation:
        raise ApprovalError(
            "Calibración SIN validación de campo: para aprobarla envíe "
            "confirm_without_validation=true asumiendo esa limitación",
            422,
        )
    text_value = (confirmation_text or "").strip() or None
    if status == STATUS_BILLING_ONLY and text_value is not None and text_value != NO_VALIDATION_PHRASE:
        raise ApprovalError(f"Para aprobar sin validación de campo escriba exactamente: {NO_VALIDATION_PHRASE}", 422)
    if not candidate or not documents.exists(candidate):
        raise ApprovalError("El archivo candidato ya no existe", 409)
    content = documents.read(candidate)
    if candidate_sha and documents.sha256_bytes(content) != candidate_sha:
        raise ApprovalError("El candidato no coincide con su SHA-256 registrado", 409)

    # Compatibility with the scenarios and shutdowns that take this lock before reading the model
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))"), {"mun": code})
    store = ModelStore(db)
    previous = store.active_version(network_id)
    if previous is None:
        previous = store.adopt(network_id)  # network without a version: its red_activa.inp from before F11
    if previous is None:
        raise ApprovalError(f"No existe modelo activo para '{code}'", 409)
    try:
        new_item = store.promote(
            network_id,
            content,
            source="calibracion",
            expected_parent=base_sha if base_sha else True,
            approved_by=user_id,
            calibration_id=calibration_id,
            metrics={
                "tipo": calibration_type,
                "mae_antes": float(mae_before) if mae_before is not None else None,
                "mae_despues": float(mae_after) if mae_after is not None else None,
                "pares_validados": pairs,
                "validado_en_campo": status == STATUS_PENDING,
            },
        )
    except PromotionConflict as exc:
        raise ApprovalError("El modelo activo cambió después de generar este candidato; recalibre", 409) from exc
    backup = documents.ref(previous.object_key)

    db.execute(
        text("""
            UPDATE calibrations SET status = 'aprobado', approved_by = :usr,
                   approved_at = NOW(), approval_backup_inp_file = :resp,
                   approved_model_sha256 = :sha, confirmation_text = :txt, model_version_id = :ver
            WHERE id = :id
        """),
        {
            "usr": user_id,
            "resp": backup,
            "id": calibration_id,
            "sha": new_item.sha256,
            "ver": new_item.id,
            "txt": text_value if status == STATUS_BILLING_ONLY else None,
        },
    )
    db.commit()
    logger.info(
        "[CAL] Calibración %d aprobada por %s: versión %d del modelo (antes %d)",
        calibration_id,
        user_id,
        new_item.id,
        previous.id,
    )
    return {
        "calibracion_id": calibration_id,
        "estado": STATUS_APPROVED,
        "estado_previo": status,
        "modelo_activo": documents.ref(new_item.object_key),
        "modelo_version_id": new_item.id,
        "modelo_version_anterior_id": previous.id,
        "respaldo": backup,
        "modelo_sha256": new_item.sha256,
        "validado_en_campo": status == STATUS_PENDING,
    }


def _get_pressure_measurements(
    db: Session, network_id: int, day_count: int = 30, *, only_measured: bool = False
) -> dict[tuple[str, int], float]:
    """
    MEASURED pressures (telemetry/field) averaged by (node, hour of the local day).

    Sources: telemetry_averages (aggregated 'valido' readings) and field_measurements (spot pressure
    gauge and data logger, week 2). simulation_results used to be used, that is, the model was
    validated against its own output (audit R2). ``only_measured`` leaves out the readings seeded for tests
    (``samples = -1``): the roughness calibration (E1c) uses it.

    Returns:
        {(node_id, hour 0-23): pressure in mwc}. {} if there are no measurements.
    """
    rows = db.execute(
        text(
            """
            SELECT node_id, hour, AVG(pressure) AS pressure
            FROM (
                SELECT node_id,
                       EXTRACT(HOUR FROM window_start AT TIME ZONE 'America/Bogota')::int AS hour,
                       mean_value AS pressure
                FROM telemetry_averages
                WHERE network_id = :mun_id
                  AND sensor_type = 'presion'
                  AND window_start > NOW() - make_interval(days => :days)
                  AND (NOT :only_measured OR (COALESCE(samples, 1) >= 0 AND mean_value <> 'NaN'))
                UNION ALL
                -- Semana 2: lecturas de manómetro y data-logger
                SELECT node_id,
                       EXTRACT(HOUR FROM measured_at AT TIME ZONE 'America/Bogota')::int AS hour,
                       pressure_mwc AS pressure
                FROM field_measurements
                WHERE network_id = :mun_id
                  AND measured_at > NOW() - make_interval(days => :days)
            ) med
            GROUP BY node_id, hour
            """
        ),
        {"mun_id": network_id, "days": day_count, "only_measured": only_measured},
    ).fetchall()
    return {(str(r[0]), int(r[1])): float(r[2]) for r in rows if r[2] is not None}
