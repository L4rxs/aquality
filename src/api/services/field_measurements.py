# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Field measurements (spot pressure gauge and data logger) — week 2.

- The pressure is normalized to mwc on the server (mca, psi, bar, kPa).
- Each measurement is compared with the node's SIMULATED pressure at the hour that contains
  its date (date_bin 1 h, as in the telemetry fusion). If that hour has no simulation, the
  measurement is stored without a comparison (nothing is interpolated and "the latest" is
  not used).
- delta = measured − simulated; percentage error = delta / simulated × 100.
- Each upload recomputes the confidence levels: a node with a compared measurement moves to
  N3 (validado_campo).
"""

from __future__ import annotations

import io
import logging
import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

FACTORS_TO_MWC = {
    "mca": 1.0,
    "psi": 0.703070,  # 1 psi = 0.70307 m.c.a.
    "bar": 10.197162,  # 1 bar = 10.197 m.c.a.
    "kpa": 0.1019716,  # 1 kPa = 0.10197 m.c.a.
}
MWC_RANGE = (0.0, 150.0)  # physical range accepted for a network pressure gauge
GPS_RADIUS_M = 50.0  # maximum distance from GPS capture to node
FUTURE_TOLERANCE = timedelta(minutes=5)
MAX_AGE = timedelta(days=365)

DATE_ALIASES = ("fecha_hora", "timestamp", "fecha", "datetime", "time")
PRESSURE_ALIASES = ("presion_mca", "presion", "valor", "pressure", "value")


class MeasurementError(ValueError):
    """Invalid field data (answers 400/404/422 without storing anything)."""

    def __init__(self, message: str, http_status: int = 422):
        super().__init__(message)
        self.http_status = http_status


def to_mwc(value: float, unit: str) -> float:
    unit = (unit or "mca").strip().lower()
    if unit not in FACTORS_TO_MWC:
        raise MeasurementError(f"Unidad '{unit}' no soportada. Use: {', '.join(FACTORS_TO_MWC)}")
    return float(value) * FACTORS_TO_MWC[unit]


def validate_pressure(p_mwc: float) -> None:
    if p_mwc is None or (isinstance(p_mwc, float) and math.isnan(p_mwc)):
        raise MeasurementError("Presión vacía")
    if not (MWC_RANGE[0] <= p_mwc <= MWC_RANGE[1]):
        raise MeasurementError(
            f"Presión {p_mwc:.2f} mca fuera del rango físico aceptado [{MWC_RANGE[0]:.0f}, {MWC_RANGE[1]:.0f}] mca"
        )


def validate_date(measured_at: datetime, now: datetime | None = None) -> datetime:
    if measured_at.tzinfo is None:
        raise MeasurementError("fecha_hora debe incluir zona horaria (p. ej. -05:00)")
    now = now or datetime.now(UTC)
    if measured_at > now + FUTURE_TOLERANCE:
        raise MeasurementError("fecha_hora está en el futuro")
    if measured_at < now - MAX_AGE:
        raise MeasurementError("fecha_hora tiene más de 365 días")
    return measured_at.astimezone(UTC)


def network_exists(db: Session, network_id: int) -> bool:
    return db.execute(text("SELECT 1 FROM networks WHERE id = :m"), {"m": network_id}).fetchone() is not None


def resolve_node(
    db: Session,
    network_id: int,
    node_id: str | None,
    lat: float | None,
    lon: float | None,
) -> tuple[str, float | None]:
    """Explicit node, or the junction nearest to the GPS coordinate."""
    if node_id:
        ok = db.execute(
            text("SELECT 1 FROM nodes WHERE network_id = :m AND id = :n AND is_active"),
            {"m": network_id, "n": node_id},
        ).fetchone()
        if not ok:
            raise MeasurementError(f"El nodo '{node_id}' no existe en la red", 404)
        if lat is None or lon is None:
            return node_id, None
        dist = db.execute(
            text("""
                SELECT ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)
                FROM nodes WHERE network_id = :m AND id = :n
            """),
            {"m": network_id, "n": node_id, "lat": lat, "lon": lon},
        ).scalar()
        return node_id, float(dist) if dist is not None else None

    if lat is None or lon is None:
        raise MeasurementError("Indique nodo_id o la coordenada GPS (lat, lon)", 422)
    row = db.execute(
        text("""
            SELECT id, ST_Distance(geom::geography,
                                   ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography) AS d
            FROM nodes
            WHERE network_id = :m AND is_active AND type = 'junction' AND geom IS NOT NULL
              AND ST_DWithin(geom::geography,
                             ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radio)
            ORDER BY d LIMIT 1
        """),
        {"m": network_id, "lat": lat, "lon": lon, "radio": GPS_RADIUS_M},
    ).fetchone()
    if not row:
        raise MeasurementError(
            f"No hay ningún nudo de la red a menos de {GPS_RADIUS_M:.0f} m de la coordenada; "
            "seleccione el nodo manualmente",
            404,
        )
    return row[0], float(row[1])


def simulated_pressure(
    db: Session, network_id: int, node_id: str, measured_at_utc: datetime
) -> tuple[float | None, datetime | None]:
    row = db.execute(
        text("""
            SELECT pressure AS presion, timestamp FROM simulation_results
            WHERE network_id = :m AND node_id = :n
              AND timestamp = date_bin('1 hour', CAST(:t AS timestamptz), TIMESTAMPTZ '2000-01-01 00:00:00+00')
        """),
        {"m": network_id, "n": node_id, "t": measured_at_utc},
    ).fetchone()
    if not row or row[0] is None:
        return None, None
    return float(row[0]), row[1]


def compare(measured: float, simulated: float | None) -> dict:
    if simulated is None:
        return {"presion_simulada_mca": None, "delta_mca": None, "error_porcentual": None}
    delta = measured - simulated
    pct = (delta / simulated * 100.0) if abs(simulated) > 1e-9 else None
    return {
        "presion_simulada_mca": round(simulated, 4),
        "delta_mca": round(delta, 4),
        "error_porcentual": round(pct, 4) if pct is not None else None,
    }


def node_level(db: Session, network_id: int, node_id: str) -> dict | None:
    row = db.execute(
        text(
            "SELECT level AS nivel, confidence_level AS nivel_confianza FROM node_confidence WHERE network_id = :m AND node_id = :n"
        ),
        {"m": network_id, "n": node_id},
    ).fetchone()
    return {"nivel": int(row[0]), "nivel_confianza": row[1]} if row else None


def _insert(db: Session, row: dict) -> int | None:
    row.setdefault("plan_visita_id", None)
    return db.execute(
        text("""
            INSERT INTO field_measurements (
                network_id, node_id, measured_at, pressure_mwc, capture_type,
                instrument_code, remarks, field_worker_id, capture_geom,
                node_distance_m, batch_id, simulated_pressure_mwc, delta_mwc,
                error_pct, simulation_timestamp, visit_plan_id, model_version_id
            ) VALUES (
                :red_id, :nodo_id, :fecha_hora, :presion_mca, :tipo_captura,
                :instrumento_codigo, :observaciones, :operario_id,
                CASE WHEN :lat IS NULL OR :lon IS NULL THEN NULL
                     ELSE ST_SetSRID(ST_MakePoint(CAST(:lon AS float8), CAST(:lat AS float8)), 4326) END,
                :distancia_nodo_m, CAST(:lote_id AS uuid), :presion_simulada_mca, :delta_mca,
                :error_porcentual, :simulacion_timestamp, :plan_visita_id,
                -- F11: versión del modelo activa al comparar (N3 solo cuenta para esa versión)
                (SELECT model_version_id FROM networks WHERE id = :red_id)
            )
            ON CONFLICT DO NOTHING
            RETURNING id
        """),
        row,
    ).scalar()


def _validate_plan(db: Session, visit_plan_id: int | None, network_id: int, node: str) -> None:
    """F12: a reading against a plan must be from a point of that plan, open and of the same network."""
    if visit_plan_id is None:
        return
    from api.services.visits import PlanError, validate_reading

    try:
        validate_reading(db, visit_plan_id, network_id, node)
    except PlanError as e:
        raise MeasurementError(str(e), e.http_status) from e


def record_spot(
    db: Session,
    *,
    network_id: int,
    pressure: float,
    unit: str,
    measured_at: datetime,
    instrument_code: str,
    field_worker_id: int | None,
    node_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    remarks: str | None = None,
    visit_plan_id: int | None = None,
) -> dict:
    from api.services.confidence import recompute_levels

    if not network_exists(db, network_id):
        raise MeasurementError("Red hidráulica no encontrada", 404)
    p_mwc = to_mwc(pressure, unit)
    validate_pressure(p_mwc)
    validated_at = validate_date(measured_at)
    node, distance = resolve_node(db, network_id, node_id, lat, lon)
    _validate_plan(db, visit_plan_id, network_id, node)
    before = node_level(db, network_id, node)

    sim, sim_ts = simulated_pressure(db, network_id, node, validated_at)
    cmp = compare(p_mwc, sim)
    med_id = _insert(
        db,
        {
            "red_id": network_id,
            "nodo_id": node,
            "fecha_hora": validated_at,
            "presion_mca": round(p_mwc, 4),
            "tipo_captura": "manometro_puntual",
            "instrumento_codigo": instrument_code.strip(),
            "observaciones": remarks,
            "operario_id": field_worker_id,
            "lat": lat,
            "lon": lon,
            "distancia_nodo_m": round(distance, 2) if distance is not None else None,
            "lote_id": None,
            "simulacion_timestamp": sim_ts,
            "plan_visita_id": visit_plan_id,
            **cmp,
        },
    )
    db.commit()
    recompute_levels(db, network_id)
    after = node_level(db, network_id, node)
    return {
        "id": med_id,
        "red_id": network_id,
        "nodo_id": node,
        "fecha_hora": validated_at.isoformat(),
        "presion_mca": round(p_mwc, 4),
        "unidad_original": unit,
        "distancia_nodo_m": round(distance, 2) if distance is not None else None,
        **cmp,
        "comparada": sim is not None,
        "motivo_sin_comparacion": None if sim is not None else "No hay simulación guardada para la hora de la medición",
        "confianza_antes": before,
        "confianza_despues": after,
        "plan_visita_id": visit_plan_id,
    }


def read_datalogger_csv(content: bytes) -> pd.DataFrame:
    try:
        text_value = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise MeasurementError("El CSV debe estar en UTF-8", 400) from exc
    sep = ";" if text_value.count(";") > text_value.count(",") else ","
    try:
        df = pd.read_csv(io.StringIO(text_value), sep=sep, dtype=str)
    except Exception as exc:
        raise MeasurementError(f"CSV ilegible: {exc}", 400) from exc
    cols = {c.strip().lower(): c for c in df.columns}
    date_col = next((cols[a] for a in DATE_ALIASES if a in cols), None)
    pressure_col = next((cols[a] for a in PRESSURE_ALIASES if a in cols), None)
    if not date_col or not pressure_col:
        raise MeasurementError(
            "El CSV debe tener una columna de fecha ("
            + ", ".join(DATE_ALIASES)
            + ") y una de presión ("
            + ", ".join(PRESSURE_ALIASES)
            + ")",
            400,
        )
    return df[[date_col, pressure_col]].rename(columns={date_col: "fecha", pressure_col: "presion"})


def record_datalogger(
    db: Session,
    *,
    network_id: int,
    content: bytes,
    unit: str,
    instrument_code: str,
    field_worker_id: int | None,
    time_zone: str = "America/Bogota",
    node_id: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    remarks: str | None = None,
    visit_plan_id: int | None = None,
) -> dict:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    from api.services.confidence import recompute_levels

    if not network_exists(db, network_id):
        raise MeasurementError("Red hidráulica no encontrada", 404)
    try:
        tz = ZoneInfo(time_zone)
    except ZoneInfoNotFoundError as exc:
        raise MeasurementError(f"Zona horaria desconocida: {time_zone}", 400) from exc
    if (unit or "mca").strip().lower() not in FACTORS_TO_MWC:
        raise MeasurementError(f"Unidad '{unit}' no soportada. Use: {', '.join(FACTORS_TO_MWC)}", 400)

    df = read_datalogger_csv(content)
    if df.empty:
        raise MeasurementError("El CSV no tiene filas", 400)
    node, distance = resolve_node(db, network_id, node_id, lat, lon)
    _validate_plan(db, visit_plan_id, network_id, node)
    before = node_level(db, network_id, node)
    batch = str(uuid.uuid4())

    rejected: list[dict] = []
    rows: list[dict] = []
    for i, r in df.iterrows():
        line = int(i) + 2  # header = line 1
        try:
            ts = pd.to_datetime(str(r["fecha"]).strip(), errors="raise")
            measured_at = ts.to_pydatetime()
            if measured_at.tzinfo is None:
                measured_at = measured_at.replace(tzinfo=tz)
            measured_at = validate_date(measured_at)
            p_mwc = to_mwc(float(str(r["presion"]).strip().replace(",", ".")), unit)
            validate_pressure(p_mwc)
        except MeasurementError as e:
            rejected.append({"linea": line, "error": str(e)})
            continue
        except Exception:
            logger.warning("Campo: fila del CSV con fecha o presión no interpretable; se rechaza", exc_info=True)
            rejected.append({"linea": line, "error": "fecha o presión no interpretable"})
            continue
        sim, sim_ts = simulated_pressure(db, network_id, node, measured_at)
        rows.append(
            {
                "red_id": network_id,
                "nodo_id": node,
                "fecha_hora": measured_at,
                "presion_mca": round(p_mwc, 4),
                "tipo_captura": "datalogger_csv",
                "instrumento_codigo": instrument_code.strip(),
                "observaciones": remarks,
                "operario_id": field_worker_id,
                "lat": lat,
                "lon": lon,
                "distancia_nodo_m": round(distance, 2) if distance is not None else None,
                "lote_id": batch,
                "simulacion_timestamp": sim_ts,
                "plan_visita_id": visit_plan_id,
                **compare(p_mwc, sim),
            }
        )

    inserted = [f for f in rows if _insert(db, f) is not None]
    db.commit()
    recompute_levels(db, network_id)

    compared = [f for f in inserted if f["delta_mca"] is not None]
    deltas = [f["delta_mca"] for f in compared]
    return {
        "lote_id": batch,
        "red_id": network_id,
        "nodo_id": node,
        "distancia_nodo_m": round(distance, 2) if distance is not None else None,
        "filas_csv": int(len(df)),
        "insertadas": len(inserted),
        "duplicadas": len(rows) - len(inserted),
        "rechazadas": rejected,
        "comparadas": len(compared),
        "sin_simulacion": len(inserted) - len(compared),
        "mae_mca": round(sum(abs(d) for d in deltas) / len(deltas), 4) if deltas else None,
        "sesgo_mca": round(sum(deltas) / len(deltas), 4) if deltas else None,
        "desde": min((f["fecha_hora"] for f in inserted), default=None),
        "hasta": max((f["fecha_hora"] for f in inserted), default=None),
        "confianza_antes": before,
        "confianza_despues": node_level(db, network_id, node),
        "plan_visita_id": visit_plan_id,
    }


def list_measurements(db: Session, network_id: int, node_id: str | None, limit: int) -> dict[str, Any]:
    """Measurements of the network (or of one node), most recent first."""
    node_filter = " AND m.node_id = :n" if node_id else ""
    rows = db.execute(
        text(f"""
            SELECT m.id, m.node_id, m.measured_at, m.pressure_mwc, m.capture_type, m.instrument_code, m.remarks,
                   m.node_distance_m, m.simulated_pressure_mwc, m.delta_mwc, m.error_pct, m.batch_id, u.username,
                   m.created_at, m.visit_plan_id
            FROM field_measurements m
            LEFT JOIN users u ON u.id = m.field_worker_id
            WHERE m.network_id = :m {node_filter}
            ORDER BY m.measured_at DESC
            LIMIT :lim
        """),
        {"m": network_id, "n": node_id, "lim": limit},
    ).fetchall()
    f = lambda v: float(v) if v is not None else None  # noqa: E731
    return {
        "red_id": network_id,
        "total": len(rows),
        "mediciones": [
            {
                "id": r[0],
                "nodo_id": r[1],
                "fecha_hora": r[2].isoformat(),
                "presion_mca": f(r[3]),
                "tipo_captura": r[4],
                "instrumento_codigo": r[5],
                "observaciones": r[6],
                "distancia_nodo_m": f(r[7]),
                "presion_simulada_mca": f(r[8]),
                "delta_mca": f(r[9]),
                "error_porcentual": f(r[10]),
                "lote_id": str(r[11]) if r[11] else None,
                "operario": r[12],
                "registrada_en": r[13].isoformat(),
                "plan_visita_id": r[14],
            }
            for r in rows
        ],
    }


def metrics(db: Session, network_id: int) -> dict:
    # F6: the |measured − simulated| thresholds come from audit_rules (they were fixed at 2 and 5 mwc). Without the
    # rule's value, the percentage is "Sin datos" (None).
    from api.services.regulatory import RegulatoryService

    validation = RegulatoryService(db).validation_thresholds()
    warning_text, wing = validation["advertencia"]["valor"], validation["alarma"]["valor"]
    r = db.execute(
        text("""
            SELECT COUNT(*),
                   COUNT(delta_mwc),
                   AVG(ABS(delta_mwc)),
                   SQRT(AVG(delta_mwc * delta_mwc)),
                   AVG(delta_mwc),
                   COUNT(DISTINCT node_id) FILTER (WHERE delta_mwc IS NOT NULL),
                   COUNT(*) FILTER (WHERE capture_type = 'manometro_puntual'),
                   COUNT(*) FILTER (WHERE capture_type = 'datalogger_csv'),
                   COUNT(*) FILTER (WHERE ABS(delta_mwc) <= CAST(:adv AS NUMERIC)),
                   COUNT(*) FILTER (WHERE ABS(delta_mwc) <= CAST(:ala AS NUMERIC)),
                   MIN(measured_at), MAX(measured_at)
            FROM field_measurements WHERE network_id = :m
        """),
        {"m": network_id, "adv": warning_text, "ala": wing},
    ).one()
    total_nodes = (
        db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m AND is_active"), {"m": network_id}).scalar()
        or 0
    )
    n_cmp = int(r[1] or 0)
    f = lambda v: round(float(v), 4) if v is not None else None  # noqa: E731
    return {
        "red_id": network_id,
        "mediciones": int(r[0] or 0),
        "comparadas": n_cmp,
        "mae_mca": f(r[2]),
        "rmse_mca": f(r[3]),
        "sesgo_mca": f(r[4]),
        "nodos_medidos": int(r[5] or 0),
        "total_nodos": int(total_nodes),
        "porcentaje_nodos_medidos": round(100.0 * int(r[5] or 0) / total_nodes, 1) if total_nodes else 0.0,
        "por_tipo": {"manometro_puntual": int(r[6] or 0), "datalogger_csv": int(r[7] or 0)},
        # % of comparisons with |Δ| within the warning threshold and within the alarm one
        "pct_dentro_advertencia": round(100.0 * int(r[8] or 0) / n_cmp, 1)
        if n_cmp and warning_text is not None
        else None,
        "pct_dentro_alarma": round(100.0 * int(r[9] or 0) / n_cmp, 1) if n_cmp and wing is not None else None,
        "umbrales_validacion": validation,
        "desde": r[10].isoformat() if r[10] else None,
        "hasta": r[11].isoformat() if r[11] else None,
        "nota": "delta = medido − simulado de la misma hora; solo mediciones con simulación de esa hora.",
    }
