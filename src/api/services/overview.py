# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Overview of the operations centre: KPIs and timeline of the digital twin (F10a).

It used to live in the overview router. It gathers balance and NRW, demand of the latest
simulation, alerts, model statistics and the status of the AI (F5: only on real telemetry;
without data it is ``None``, never 0).
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services import ai_telemetry

logger = logging.getLogger(__name__)


def _number(value: Any, decimals: int | None = None) -> float | None:
    """The value as float (rounded if asked); None if there is no data. A measured 0 is still 0."""
    if value is None:
        return None
    return float(value) if decimals is None else round(float(value), decimals)


def _recommendations(nrw_pct: float | None, real_losses: float | None, min_night_flow: float | None) -> list[str]:
    """Recommendations of the balance; without any indicator it never claims the network is fine."""
    if nrw_pct is None and real_losses is None and min_night_flow is None:
        return ["Sin datos suficientes en base de datos para generar recomendaciones."]
    items = []
    if nrw_pct is not None and nrw_pct > 30:
        items.append("IANC Crítico (>30%). Priorizar detección activa de fugas y revisión de macromedidores.")
    elif nrw_pct is not None and nrw_pct > 20:
        items.append("IANC Elevado (>20%). Optimizar gestión de presiones en sectores críticos.")
    if real_losses is not None and real_losses > 15:
        items.append("Pérdidas reales exceden el 15%. Inspeccionar tramos con mayor índice de roturas.")
    if min_night_flow is not None and min_night_flow > 1500:
        items.append("Caudal Mínimo Nocturno (CMN) anómalo. Indicio fuerte de fugas activas no reportadas.")
    if items:
        return items
    if nrw_pct is None:
        return ["Sin IANC calculado: no se puede evaluar el nivel de pérdidas."]
    return ["Parámetros dentro de los estándares operativos. Mantener monitoreo."]


def dashboard(db: Session, m_id: int) -> dict[str, Any]:
    """Aggregated KPIs of the overview for the network ``m_id``."""
    # 1. Balance and NRW (last 7 records)
    balance_rows = db.execute(
        text("""
        SELECT nrw_pct AS ianc_pct, real_losses_pct AS perdidas_reales_pct,
               apparent_losses_pct AS perdidas_aparentes_pct, authorized_consumption_pct AS consumo_autorizado_pct,
               min_night_flow_l_conn_day AS cmn_l_con_dia
        FROM water_balance
        WHERE network_id = :m
        ORDER BY timestamp DESC
        LIMIT 7
    """),
        {"m": m_id},
    ).fetchall()

    # S0 (P1-04): without records or with an empty column it is None ("Sin datos"), never 0
    current = balance_rows[0] if balance_rows else None
    nrw_pct = _number(current.ianc_pct) if current else None
    real_losses = _number(current.perdidas_reales_pct) if current else None
    min_night_flow = _number(current.cmn_l_con_dia) if current else None
    previous_nrw = _number(balance_rows[1].ianc_pct) if len(balance_rows) > 1 else None
    nrw_delta = round(nrw_pct - previous_nrw, 2) if nrw_pct is not None and previous_nrw is not None else None
    balance_data = {
        "ianc_pct": nrw_pct,
        "perdidas_reales_pct": real_losses,
        "perdidas_aparentes_pct": _number(current.perdidas_aparentes_pct) if current else None,
        "consumo_autorizado_pct": _number(current.consumo_autorizado_pct) if current else None,
        "cmn_l_con_dia": min_night_flow,
        # Chronological history (oldest to newest)
        "historial_7d": [float(r.ianc_pct) for r in reversed(balance_rows) if r.ianc_pct is not None],
        "recomendaciones": _recommendations(nrw_pct, real_losses, min_night_flow),
    }

    # 2. Total demand of this network's most recent simulation. Averaging per node and limiting it to a moving one-hour
    #    window made large networks report values close to zero (and 0.0 when rounded).
    demand_rows = db.execute(
        text("""
        SELECT rs.timestamp, SUM(rs.demand) AS demanda_total
        FROM simulation_results rs
        JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
        WHERE n.type = 'junction' AND rs.network_id = :m
        GROUP BY rs.timestamp
        ORDER BY rs.timestamp DESC
        LIMIT 2
    """),
        {"m": m_id},
    ).fetchall()

    current_demand_lps = _number(demand_rows[0].demanda_total, 1) if demand_rows else None
    previous_demand = _number(demand_rows[1].demanda_total) if len(demand_rows) > 1 else None
    trend_demand = None  # without two simulated hours there is no trend
    if current_demand_lps is not None and previous_demand is not None:
        demand = float(demand_rows[0].demanda_total)
        trend_demand = "stable"
        if previous_demand > 0 and demand > previous_demand * 1.05:
            trend_demand = "up"
        elif previous_demand > 0 and demand < previous_demand * 0.95:
            trend_demand = "down"
    # 3. Alertas
    alert_rows = db.execute(
        text("""
        SELECT severity AS severidad, COUNT(*) as cnt
        FROM alerts
        WHERE is_active = TRUE AND network_id = :m
        GROUP BY severity
    """),
        {"m": m_id},
    ).fetchall()

    recent_alerts = db.execute(
        text("""
        SELECT id, type AS tipo, severity AS severidad, description AS descripcion, origin AS origen
        FROM alerts
        WHERE is_active = TRUE AND network_id = :m
        ORDER BY created_at DESC LIMIT 5
    """),
        {"m": m_id},
    ).fetchall()

    total_alerts = sum(r.cnt for r in alert_rows)
    new_24h = (
        db.execute(
            text("""
        SELECT COUNT(*) FROM alerts
        WHERE created_at > NOW() - INTERVAL '24 hours' AND network_id = :m
    """),
            {"m": m_id},
        ).scalar()
        or 0
    )

    alerts_data = {
        "activas": total_alerts,
        "nuevas_24h": new_24h,
        "recientes": [
            {"id": r.id, "tipo": r.tipo, "severidad": r.severidad, "descripcion": r.descripcion, "origen": r.origen}
            for r in recent_alerts
        ],
    }

    # 4. EPANET Model Stats
    node_count = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": m_id}).scalar() or 0
    pipe_count = db.execute(text("SELECT COUNT(*) FROM pipes WHERE network_id = :m"), {"m": m_id}).scalar() or 0
    tank_count = (
        db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m AND type = 'tank'"), {"m": m_id}).scalar()
        or 0
    )
    pump_count = (
        db.execute(text("SELECT COUNT(*) FROM pipes WHERE network_id = :m AND type = 'pump'"), {"m": m_id}).scalar()
        or 0
    )

    pressure_stats = db.execute(
        text("""
        SELECT AVG(pressure) as avg_p, MIN(pressure) as min_p, MAX(pressure) as max_p
        FROM simulation_results
        WHERE timestamp > NOW() - INTERVAL '24 hours'
          AND network_id = :m
    """),
        {"m": m_id},
    ).one()

    # F27b: "calibrado" only with an approved calibration of this network, and the last load is the latest version of
    # the model (F11), not the latest simulation.
    calibrated = (
        db.execute(
            text("SELECT 1 FROM calibrations WHERE network_id = :m AND approved_at IS NOT NULL LIMIT 1"), {"m": m_id}
        ).first()
        is not None
    )
    last_upload = db.execute(
        text("SELECT max(created_at) FROM model_versions WHERE network_id = :m"), {"m": m_id}
    ).scalar()

    version_name = (
        db.execute(text("SELECT name AS nombre FROM networks WHERE id = :m"), {"m": m_id}).scalar() or f"Red {m_id}"
    )

    epanet_data = {
        "nodos": node_count,
        "tuberias": pipe_count,
        "tanques": tank_count,
        "bombas": pump_count,
        "presion_media_mca": _number(pressure_stats.avg_p, 1),
        "rango_presion": {"min": _number(pressure_stats.min_p, 1), "max": _number(pressure_stats.max_p, 1)},
        "version": version_name,
        "calibrado": calibrated,
        "ultima_carga_inp": last_upload.isoformat() if last_upload else None,
    }

    # 5. Artificial intelligence (N-HiTS and STUMPY), F5: only on real telemetry. Without metadata or data: None ("Sin
    #    datos"), never 0.
    ai_precision_mape = None
    nhits_version = None
    nhits_mape = None

    meta_path = "/app/ia/modelos/global_nhits/metadatos.json"
    meta = {}
    if os.path.exists(meta_path):
        try:
            with open(meta_path) as f:
                meta = json.load(f)
                if "mape_val" in meta:
                    nhits_mape = round(float(meta["mape_val"]), 2)
                    ai_precision_mape = round(100.0 - nhits_mape, 1)
                if "version" in meta:
                    nhits_version = meta["version"]
        except OSError, ValueError, TypeError:
            # Unreadable model metadata: "Sin datos" is reported, not an assumed value
            logger.warning("Metadatos de N-HiTS ilegibles en %s", meta_path, exc_info=True)

    ai_status = ai_telemetry.telemetry_status(db, m_id)
    last_forecast = db.execute(
        text("""
        SELECT MAX(timestamp) FROM demand_forecasts WHERE network_id = :m
    """),
        {"m": m_id},
    ).scalar()
    if not ai_status["pronostico"]["disponible"]:
        last_forecast = None  # without telemetry there is no current forecast

    # AI anomalies on real telemetry, by severity (the breakdown used to be fixed fractions of the total).
    by_severity = {
        r.severidad: r.cnt
        for r in db.execute(
            text("""
        SELECT severity AS severidad, COUNT(*) AS cnt
          FROM alerts
         WHERE network_id = :m AND origin = 'ia_telemetria'
           AND created_at > NOW() - INTERVAL '7 days'
         GROUP BY severity
    """),
            {"m": m_id},
        )
    }
    detection_ok = ai_status["deteccion"]["disponible"]
    # F24c (D-M2-11): there are readings even if not enough for detection, and they may be test-only (seeded with
    # sample count = -1): the panel says so instead of "no data is arriving".
    pressure = ai_status["deteccion"]["presion"]
    telemetry_source = db.execute(
        text("""
        SELECT COUNT(DISTINCT node_id) AS sensores,
               COALESCE(BOOL_OR(samples = -1), FALSE) AS prueba,
               COALESCE(BOOL_OR(samples >= 0), FALSE) AS reales
          FROM telemetry_averages
         WHERE network_id = :m AND window_start > NOW() - make_interval(days => :d)
    """),
        {"m": m_id, "d": ai_telemetry.DETECTION_DAYS},
    ).one()
    total_anomalies_7d = sum(by_severity.values()) if detection_ok else None

    ai_data = {
        "nhits_version": nhits_version,
        "nhits_mape_7d": nhits_mape,
        "ultima_prediccion": last_forecast.isoformat() if last_forecast else None,
        "ia_sin_datos": last_forecast is None and "mape_val" not in meta,
        "deteccion_disponible": detection_ok,
        "pronostico_disponible": ai_status["pronostico"]["disponible"],
        "mensaje_sin_sensores": ai_status["deteccion"]["mensaje"],
        "telemetria_sensores": int(telemetry_source.sensores or 0),
        "telemetria_solo_prueba": bool(telemetry_source.prueba and not telemetry_source.reales),
        "telemetria_con_prueba": bool(telemetry_source.prueba),
        "horas_presion": pressure["horas_max"],
        "horas_requeridas_deteccion": pressure["horas_requeridas"],
        "stumpy_anomalias_7d": total_anomalies_7d,
        "stumpy_breakdown": {
            "critical": by_severity.get("critical", 0) + by_severity.get("alta", 0),
            "warning": by_severity.get("warning", 0),
            "info": by_severity.get("info", 0),
        }
        if detection_ok
        else None,
    }

    return {
        "sin_datos": not balance_rows,
        "ianc_pct": nrw_pct,
        "ianc_delta": nrw_delta,
        "demanda_actual_lps": current_demand_lps,
        "demanda_tendencia": trend_demand,
        "ia_precision_mape": ai_precision_mape,
        "modelo_epanet": epanet_data,
        "ia": ai_data,
        "balance": balance_data,
        "alertas": alerts_data,
    }


def timeline(db: Session, m_id: int, limit: int) -> dict[str, Any]:
    """Recent events (simulations, anomalies, forecasts and balances), most recent first."""
    events: list[dict[str, Any]] = []
    # 1. Simulaciones recientes
    sims = db.execute(
        text("""
        SELECT id, status AS estado, created_at FROM simulations
        WHERE network_id = :m ORDER BY created_at DESC LIMIT :l
    """),
        {"m": m_id, "l": 5},
    ).fetchall()
    for s in sims:
        events.append(
            {
                "id": f"sim_{s.id}",
                "tipo": "simulacion",
                "mensaje": f"Simulación hidráulica {s.estado}",
                "timestamp": s.created_at.isoformat(),
                "metadata": f"ID: {s.id}",
            }
        )

    # 2. Detecciones STUMPY
    anoms = db.execute(
        text("""
        SELECT id, node_id AS nodo_id, metric AS metrica, timestamp FROM anomaly_detections
        WHERE is_anomaly = TRUE AND network_id = :m ORDER BY timestamp DESC LIMIT :l
    """),
        {"m": m_id, "l": 5},
    ).fetchall()
    for a in anoms:
        events.append(
            {
                "id": f"anom_{a.id}",
                "tipo": "stumpy",
                "mensaje": f"Anomalía en {a.nodo_id} detectada",
                "timestamp": a.timestamp.isoformat(),
                "metadata": f"Métrica: {a.metrica}",
            }
        )

    # 3. N-HiTS forecasts (grouped by hour)
    preds = db.execute(
        text("""
        SELECT MAX(timestamp) as ts, COUNT(DISTINCT node_id) as nodos
        FROM demand_forecasts
        WHERE network_id = :m
        GROUP BY DATE_TRUNC('hour', timestamp)
        ORDER BY ts DESC LIMIT 3
    """),
        {"m": m_id},
    ).fetchall()
    for i, p in enumerate(preds):
        events.append(
            {
                "id": f"pred_{i}",
                "tipo": "nhits",
                "mensaje": "Predicción de demanda N-HiTS generada",
                "timestamp": p.ts.isoformat(),
                "metadata": f"Para {p.nodos} nodos",
            }
        )

    # 4. Balance runs
    balances = db.execute(
        text("""
        SELECT id, nrw_pct AS ianc_pct, timestamp FROM water_balance
        WHERE network_id = :m ORDER BY timestamp DESC LIMIT 3
    """),
        {"m": m_id},
    ).fetchall()
    for b in balances:
        events.append(
            {
                "id": f"bal_{b.id}",
                "tipo": "balance",
                "mensaje": "Balance hídrico diario recalculado",
                "timestamp": b.timestamp.isoformat(),
                "metadata": f"IANC: {float(b.ianc_pct):.1f}%" if b.ianc_pct is not None else "IANC: Sin datos",
            }
        )

    # Ordenar globalmente
    events.sort(key=lambda x: x["timestamp"], reverse=True)

    # Without real events: an honest empty list (the frontend shows the empty state).
    return {"eventos": events[:limit], "sin_datos": len(events) == 0}


_SIMULATION_SERIES_SQL = text("""
    WITH ultima AS (SELECT MAX(timestamp) AS t FROM simulation_results WHERE network_id = :m)
    SELECT rs.timestamp,
           SUM(rs.demand) FILTER (WHERE n.type = 'junction') AS demanda,
           MIN(rs.pressure) FILTER (WHERE n.type = 'junction') AS presion_min,
           AVG(rs.pressure) FILTER (WHERE n.type = 'junction') AS presion_media
      FROM simulation_results rs
      JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id, ultima
     WHERE rs.network_id = :m
       AND rs.timestamp > ultima.t - INTERVAL '24 hours'
       AND rs.timestamp <= ultima.t
     GROUP BY rs.timestamp
     ORDER BY rs.timestamp
""")


def simulation_series(db: Session, m_id: int) -> dict[str, Any]:
    """Total demand and minimum and average pressure per hour of the latest simulation (24 h).

    It is the model, not a measurement: the response says so in ``origen`` and the interface
    labels it "simulación". Without a simulation, ``sin_datos``.
    """
    rows = db.execute(_SIMULATION_SERIES_SQL, {"m": m_id}).all()
    if not rows:
        return {
            "origen": "simulacion",
            "sin_datos": True,
            "horas": [],
            "demanda_lps": [],
            "presion_min_mca": [],
            "presion_media_mca": [],
        }

    def _r(v: Any) -> float | None:
        return round(float(v), 2) if v is not None else None

    return {
        "origen": "simulacion",
        "sin_datos": False,
        "horas": [f.timestamp.isoformat() for f in rows],
        "demanda_lps": [_r(f.demanda) for f in rows],
        "presion_min_mca": [_r(f.presion_min) for f in rows],
        "presion_media_mca": [_r(f.presion_media) for f in rows],
    }
