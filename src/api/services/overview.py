# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Overview of the operations centre: KPIs and timeline of the digital twin (F10a).

It used to live in the overview router. It gathers balance and NRW, demand of the latest
simulation, alerts, model statistics and the status of the AI (F5: only on real telemetry;
without data it is ``None``, never 0).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services import ai_telemetry
from api.services.analytics.detection import NIGHT_METHOD, RESIDUAL_METHOD
from api.services.analytics.rules import BalanceThresholds, balance_thresholds


def _number(value: Any, decimals: int | None = None) -> float | None:
    """The value as float (rounded if asked); None if there is no data. A measured 0 is still 0."""
    if value is None:
        return None
    return float(value) if decimals is None else round(float(value), decimals)


NO_NRW_MESSAGE = "Sin datos de pérdidas: el modelo no puede medirlas. El IANC necesita macromedición y facturación del mismo periodo."


def _fmt_pct(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def _recommendations(
    nrw_pct: float | None,
    real_losses: float | None,
    thresholds: BalanceThresholds,
) -> list[str]:
    """Recommendations of the measured balance using thresholds from ``audit_rules``."""
    if nrw_pct is None and real_losses is None:
        return [NO_NRW_MESSAGE]
    items: list[str] = []
    critical = thresholds.critical_nrw_pct
    elevated = thresholds.elevated_nrw_pct
    real_limit = thresholds.real_losses_pct

    if nrw_pct is not None and critical is not None and nrw_pct > critical:
        items.append(
            f"IANC sobre el umbral técnico crítico (>{_fmt_pct(critical)} %). "
            "Priorizar la detección activa de fugas y revisar los macromedidores."
        )
    elif nrw_pct is not None and elevated is not None and nrw_pct > elevated:
        items.append(f"IANC elevado (>{_fmt_pct(elevated)} %). Revisar la gestión de presiones en sectores críticos.")
    if real_losses is not None and real_limit is not None and real_losses > real_limit:
        items.append(
            f"Las pérdidas reales exceden el umbral técnico ({_fmt_pct(real_limit)} %). "
            "Inspeccionar tramos con mayor índice de roturas."
        )
    if items:
        return items
    if nrw_pct is None:
        return ["Sin IANC calculado: no se puede evaluar el nivel de pérdidas."]
    if critical is None and elevated is None:
        return ["Sin umbral técnico activo para evaluar el IANC."]
    return ["IANC dentro de los umbrales técnicos configurados."]


def dashboard(db: Session, m_id: int) -> dict[str, Any]:
    """Aggregated KPIs of the overview for the network ``m_id``."""
    thresholds = balance_thresholds(db)
    # 1. Balance and NRW (last 7 records)
    balance_rows = db.execute(
        text("""
        SELECT CASE WHEN nrw_source = 'macromedicion' THEN nrw_pct END AS nrw_pct,
               CASE WHEN nrw_source = 'macromedicion' THEN real_losses_pct END AS real_losses_pct,
               CASE WHEN nrw_source = 'macromedicion' THEN apparent_losses_pct END AS apparent_losses_pct,
               CASE WHEN nrw_source = 'macromedicion' THEN authorized_consumption_pct END AS authorized_consumption_pct,
               min_night_flow_l_conn_day
        FROM water_balance
        WHERE network_id = :m
        ORDER BY timestamp DESC
        LIMIT 7
    """),
        {"m": m_id},
    ).fetchall()

    # S0 (P1-04): without records or with an empty column it is None ("Sin datos"), never 0
    current = balance_rows[0] if balance_rows else None
    nrw_pct = _number(current.nrw_pct) if current else None
    real_losses = _number(current.real_losses_pct) if current else None
    min_simulated_demand = _number(current.min_night_flow_l_conn_day) if current else None
    previous_nrw = _number(balance_rows[1].nrw_pct) if len(balance_rows) > 1 else None
    nrw_delta = round(nrw_pct - previous_nrw, 2) if nrw_pct is not None and previous_nrw is not None else None
    balance_data = {
        "nrw_pct": nrw_pct,
        "real_losses_pct": real_losses,
        "apparent_losses_pct": _number(current.apparent_losses_pct) if current else None,
        "authorized_consumption_pct": _number(current.authorized_consumption_pct) if current else None,
        "min_night_flow_l_conn_day": min_simulated_demand,
        # Chronological history (oldest to newest)
        "history_7d": [float(r.nrw_pct) for r in reversed(balance_rows) if r.nrw_pct is not None],
        "recommendations": _recommendations(nrw_pct, real_losses, thresholds),
    }

    # 2. Total demand of this network's most recent simulation. Averaging per node and limiting it to a moving one-hour
    #    window made large networks report values close to zero (and 0.0 when rounded).
    demand_rows = db.execute(
        text("""
        SELECT rs.timestamp, SUM(rs.demand) AS total_demand
        FROM simulation_results rs
        JOIN nodes n ON rs.node_id = n.id AND rs.network_id = n.network_id
        WHERE n.type = 'junction' AND rs.network_id = :m
        GROUP BY rs.timestamp
        ORDER BY rs.timestamp DESC
        LIMIT 2
    """),
        {"m": m_id},
    ).fetchall()

    current_demand_lps = _number(demand_rows[0].total_demand, 1) if demand_rows else None
    previous_demand = _number(demand_rows[1].total_demand) if len(demand_rows) > 1 else None
    trend_demand = None  # without two simulated hours there is no trend
    if current_demand_lps is not None and previous_demand is not None:
        demand = float(demand_rows[0].total_demand)
        trend_demand = "stable"
        if previous_demand > 0 and demand > previous_demand * 1.05:
            trend_demand = "up"
        elif previous_demand > 0 and demand < previous_demand * 0.95:
            trend_demand = "down"
    # 3. Alertas
    alert_rows = db.execute(
        text("""
        SELECT severity, COUNT(*) as cnt
        FROM alerts
        WHERE is_active = TRUE AND network_id = :m
        GROUP BY severity
    """),
        {"m": m_id},
    ).fetchall()

    recent_alerts = db.execute(
        text("""
        SELECT id, type, severity, description, origin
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
        "active": total_alerts,
        "new_24h": new_24h,
        "recent": [
            {"id": r.id, "type": r.type, "severity": r.severity, "description": r.description, "origin": r.origin}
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

    version_name = db.execute(text("SELECT name FROM networks WHERE id = :m"), {"m": m_id}).scalar() or f"Red {m_id}"

    epanet_data = {
        "nodes": node_count,
        "pipes": pipe_count,
        "tanks": tank_count,
        "pumps": pump_count,
        "mean_pressure_mwc": _number(pressure_stats.avg_p, 1),
        "pressure_range": {"min": _number(pressure_stats.min_p, 1), "max": _number(pressure_stats.max_p, 1)},
        "version": version_name,
        "is_calibrated": calibrated,
        "last_inp_load": last_upload.isoformat() if last_upload else None,
    }

    # 5. Artificial intelligence, F5: only on real telemetry. Without data: None ("Sin datos"), never 0. E1a: the
    #    forecast and its error come from the stored runs, only while one of them is still valid.
    ai_status = ai_telemetry.telemetry_status(db, m_id)
    current_forecast = db.execute(
        text("""
        SELECT MAX(created_at) AS created_at, AVG(100 * (metrics -> model ->> 'wape')::float8) AS error_pct,
               COUNT(DISTINCT model) AS models, MIN(model) AS model
          FROM (SELECT DISTINCT ON (node_id) id, model, metrics, created_at
                  FROM forecast_runs WHERE network_id = :m
                 ORDER BY node_id, created_at DESC, id DESC) r
         WHERE EXISTS (SELECT 1 FROM demand_forecasts f
                        WHERE f.run_id = r.id AND f."timestamp" > NOW() - INTERVAL '1 hour')
    """),
        {"m": m_id},
    ).one()
    last_forecast = current_forecast.created_at
    forecast_error = _number(current_forecast.error_pct, 2)

    # AI anomalies on real telemetry, by severity (the breakdown used to be fixed fractions of the total).
    by_severity = {
        r.severity: r.cnt
        for r in db.execute(
            text("""
        SELECT severity, COUNT(*) AS cnt
          FROM alerts
         WHERE network_id = :m AND origin = 'ia_telemetria'
           AND created_at > NOW() - INTERVAL '7 days'
         GROUP BY severity
    """),
            {"m": m_id},
        )
    }
    detection_ok = ai_status["detection"]["is_available"]
    # F24c (D-M2-11): there are readings even if not enough for detection, and they may be test-only (seeded with
    # sample count = -1): the panel says so instead of "no data is arriving".
    pressure = ai_status["detection"]["pressure"]
    telemetry_source = db.execute(
        text("""
        SELECT COUNT(DISTINCT node_id) AS sensors,
               COALESCE(BOOL_OR(samples = -1), FALSE) AS has_test,
               COALESCE(BOOL_OR(samples >= 0), FALSE) AS has_measured
          FROM telemetry_averages
         WHERE network_id = :m AND window_start > NOW() - make_interval(days => :d)
    """),
        {"m": m_id, "d": ai_telemetry.DETECTION_DAYS},
    ).one()
    total_anomalies_7d = sum(by_severity.values()) if detection_ok else None

    ai_data = {
        "forecast_model": current_forecast.model if current_forecast.models == 1 else None,
        "forecast_error_pct": forecast_error,
        "last_forecast": last_forecast.isoformat() if last_forecast else None,
        "ai_without_data": last_forecast is None,
        "detection_available": detection_ok,
        "forecast_available": ai_status["forecast"]["is_available"],
        "no_sensors_message": ai_status["detection"]["message"],
        "telemetry_sensors": int(telemetry_source.sensors or 0),
        "telemetry_only_test": bool(telemetry_source.has_test and not telemetry_source.has_measured),
        "telemetry_with_test": bool(telemetry_source.has_test),
        "pressure_hours": pressure["max_hours"],
        "detection_required_hours": pressure["required_hours"],
        "stumpy_anomalies_7d": total_anomalies_7d,
        "stumpy_breakdown": {
            "critical": by_severity.get("critical", 0) + by_severity.get("alta", 0),
            "warning": by_severity.get("warning", 0),
            "info": by_severity.get("info", 0),
        }
        if detection_ok
        else None,
    }

    return {
        "no_data": not balance_rows,
        "nrw_pct": nrw_pct,
        "nrw_limit_pct": thresholds.critical_nrw_pct,
        "nrw_delta": nrw_delta,
        "current_demand_lps": current_demand_lps,
        "demand_trend": trend_demand,
        "ai_mape": forecast_error,
        "epanet_model": epanet_data,
        "ai": ai_data,
        "balance": balance_data,
        "alerts": alerts_data,
    }


LEAK_MESSAGE = {
    NIGHT_METHOD: "Caudal nocturno alto en {}",
    RESIDUAL_METHOD: "Posible fuga cerca de {}: diferencia con el modelo",
}


def timeline(db: Session, m_id: int, limit: int) -> dict[str, Any]:
    """Recent events (simulations, anomalies, forecasts and balances), most recent first."""
    events: list[dict[str, Any]] = []
    # 1. Simulaciones recientes
    sims = db.execute(
        text("""
        SELECT id, status, created_at FROM simulations
        WHERE network_id = :m ORDER BY created_at DESC LIMIT :l
    """),
        {"m": m_id, "l": 5},
    ).fetchall()
    for s in sims:
        events.append(
            {
                "id": f"sim_{s.id}",
                "type": "simulacion",
                "message": f"Simulación hidráulica {s.status}",
                "timestamp": s.created_at.isoformat(),
                "metadata": f"ID: {s.id}",
            }
        )

    # 2. Detections: matrix profile, and possible leaks (E1b) on the day they were computed
    anoms = db.execute(
        text("""
        SELECT id, node_id, metric, method,
               CASE WHEN method IN ('cusum_mnf', 'cusum_residuo') THEN created_at ELSE timestamp END AS timestamp
          FROM anomaly_detections
         WHERE is_anomaly = TRUE AND network_id = :m ORDER BY 5 DESC LIMIT :l
    """),
        {"m": m_id, "l": 5},
    ).fetchall()
    for a in anoms:
        events.append(
            {
                "id": f"anom_{a.id}",
                "type": "stumpy",
                "message": LEAK_MESSAGE.get(a.method, "Anomalía en {} detectada").format(a.node_id),
                "timestamp": a.timestamp.isoformat(),
                "metadata": f"Métrica: {a.metric}",
            }
        )

    # 3. Forecast runs (E1a), one event per task
    preds = db.execute(
        text("""
        SELECT MAX(id) AS id, MAX(created_at) AS ts, COUNT(*) AS nodes
          FROM forecast_runs
         WHERE network_id = :m
         GROUP BY task_id
         ORDER BY ts DESC LIMIT 3
    """),
        {"m": m_id},
    ).fetchall()
    for p in preds:
        events.append(
            {
                "id": f"pred_{p.id}",
                "type": "forecast",
                "message": "Pronóstico de demanda generado",
                "timestamp": p.ts.isoformat(),
                "metadata": f"Para {p.nodes} {'sensor' if p.nodes == 1 else 'sensores'}",
            }
        )

    # 4. Balance runs
    balances = db.execute(
        text("""
        SELECT id, CASE WHEN nrw_source = 'macromedicion' THEN nrw_pct END AS nrw_pct, timestamp FROM water_balance
        WHERE network_id = :m ORDER BY timestamp DESC LIMIT 3
    """),
        {"m": m_id},
    ).fetchall()
    for b in balances:
        events.append(
            {
                "id": f"bal_{b.id}",
                "type": "balance",
                "message": "Balance hídrico diario recalculado",
                "timestamp": b.timestamp.isoformat(),
                "metadata": f"IANC: {float(b.nrw_pct):.1f}%" if b.nrw_pct is not None else "IANC: Sin datos",
            }
        )

    # Ordenar globalmente
    events.sort(key=lambda x: x["timestamp"], reverse=True)

    # Without real events: an honest empty list (the frontend shows the empty state).
    return {"events": events[:limit], "no_data": len(events) == 0}


_SIMULATION_SERIES_SQL = text("""
    WITH ultima AS (SELECT MAX(timestamp) AS t FROM simulation_results WHERE network_id = :m)
    SELECT rs.timestamp,
           SUM(rs.demand) FILTER (WHERE n.type = 'junction') AS demand,
           MIN(rs.pressure) FILTER (WHERE n.type = 'junction') AS min_pressure,
           AVG(rs.pressure) FILTER (WHERE n.type = 'junction') AS mean_pressure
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

    It is the model, not a measurement: the response says so in ``origin`` and the interface
    labels it "simulación". Without a simulation, ``no_data``.
    """
    rows = db.execute(_SIMULATION_SERIES_SQL, {"m": m_id}).all()
    if not rows:
        return {
            "origin": "simulacion",
            "no_data": True,
            "hours": [],
            "demand_lps": [],
            "min_pressure_mwc": [],
            "mean_pressure_mwc": [],
        }

    def _r(v: Any) -> float | None:
        return round(float(v), 2) if v is not None else None

    return {
        "origin": "simulacion",
        "no_data": False,
        "hours": [f.timestamp.isoformat() for f in rows],
        "demand_lps": [_r(f.demand) for f in rows],
        "min_pressure_mwc": [_r(f.min_pressure) for f in rows],
        "mean_pressure_mwc": [_r(f.mean_pressure) for f in rows],
    }
