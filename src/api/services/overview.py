# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Panel general del Centro de Operaciones: KPIs y línea de tiempo del gemelo digital (F10a).

Antes vivía en ``api/routers/overview.py``. Reúne balance e IANC, demanda de
la última simulación, alertas, estadísticas del modelo y el estado de la IA
(F5: solo sobre telemetría real; sin datos es ``None``, nunca 0).
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services import telemetria_ia

logger = logging.getLogger(__name__)


def _numero(valor: Any, decimales: int | None = None) -> float | None:
    """El valor como float (redondeado si se pide); None si no hay dato. Un 0 medido sigue siendo 0."""
    if valor is None:
        return None
    return float(valor) if decimales is None else round(float(valor), decimales)


def _recomendaciones(ianc_pct: float | None, perd_reales: float | None, cmn: float | None) -> list[str]:
    """Recomendaciones del balance; sin ningún indicador no se afirma que la red esté bien."""
    if ianc_pct is None and perd_reales is None and cmn is None:
        return ["Sin datos suficientes en base de datos para generar recomendaciones."]
    lista = []
    if ianc_pct is not None and ianc_pct > 30:
        lista.append("IANC Crítico (>30%). Priorizar detección activa de fugas y revisión de macromedidores.")
    elif ianc_pct is not None and ianc_pct > 20:
        lista.append("IANC Elevado (>20%). Optimizar gestión de presiones en sectores críticos.")
    if perd_reales is not None and perd_reales > 15:
        lista.append("Pérdidas reales exceden el 15%. Inspeccionar tramos con mayor índice de roturas.")
    if cmn is not None and cmn > 1500:
        lista.append("Caudal Mínimo Nocturno (CMN) anómalo. Indicio fuerte de fugas activas no reportadas.")
    if lista:
        return lista
    if ianc_pct is None:
        return ["Sin IANC calculado: no se puede evaluar el nivel de pérdidas."]
    return ["Parámetros dentro de los estándares operativos. Mantener monitoreo."]


def tablero(db: Session, m_id: int) -> dict[str, Any]:
    """KPIs agregados del panel general para la red ``m_id``."""
    # 1. Balance e IANC (últimos 7 registros)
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

    # S0 (P1-04): sin registros o con la columna vacía es None ("Sin datos"), nunca 0
    actual = balance_rows[0] if balance_rows else None
    ianc_pct = _numero(actual.ianc_pct) if actual else None
    perd_reales = _numero(actual.perdidas_reales_pct) if actual else None
    cmn = _numero(actual.cmn_l_con_dia) if actual else None
    ianc_previo = _numero(balance_rows[1].ianc_pct) if len(balance_rows) > 1 else None
    ianc_delta = round(ianc_pct - ianc_previo, 2) if ianc_pct is not None and ianc_previo is not None else None
    balance_data = {
        "ianc_pct": ianc_pct,
        "perdidas_reales_pct": perd_reales,
        "perdidas_aparentes_pct": _numero(actual.perdidas_aparentes_pct) if actual else None,
        "consumo_autorizado_pct": _numero(actual.consumo_autorizado_pct) if actual else None,
        "cmn_l_con_dia": cmn,
        # Historial cronológico (del más viejo al más nuevo)
        "historial_7d": [float(r.ianc_pct) for r in reversed(balance_rows) if r.ianc_pct is not None],
        "recomendaciones": _recomendaciones(ianc_pct, perd_reales, cmn),
    }

    # 2. Demanda total de la simulación más reciente para esta red.
    # Promediar por nodo y limitar a una ventana móvil de una hora hacía
    # que redes grandes reportaran valores cercanos a cero (y 0.0 al redondear).
    demanda_rows = db.execute(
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

    demanda_actual_lps = _numero(demanda_rows[0].demanda_total, 1) if demanda_rows else None
    demanda_previa = _numero(demanda_rows[1].demanda_total) if len(demanda_rows) > 1 else None
    demanda_tendencia = None  # sin dos horas simuladas no hay tendencia
    if demanda_actual_lps is not None and demanda_previa is not None:
        demanda = float(demanda_rows[0].demanda_total)
        demanda_tendencia = "stable"
        if demanda_previa > 0 and demanda > demanda_previa * 1.05:
            demanda_tendencia = "up"
        elif demanda_previa > 0 and demanda < demanda_previa * 0.95:
            demanda_tendencia = "down"
    # 3. Alertas
    alertas_rows = db.execute(
        text("""
        SELECT severity AS severidad, COUNT(*) as cnt
        FROM alerts
        WHERE is_active = TRUE AND network_id = :m
        GROUP BY severity
    """),
        {"m": m_id},
    ).fetchall()

    alertas_rec = db.execute(
        text("""
        SELECT id, type AS tipo, severity AS severidad, description AS descripcion, origin AS origen
        FROM alerts
        WHERE is_active = TRUE AND network_id = :m
        ORDER BY created_at DESC LIMIT 5
    """),
        {"m": m_id},
    ).fetchall()

    total_alertas = sum(r.cnt for r in alertas_rows)
    nuevas_24h = (
        db.execute(
            text("""
        SELECT COUNT(*) FROM alerts
        WHERE created_at > NOW() - INTERVAL '24 hours' AND network_id = :m
    """),
            {"m": m_id},
        ).scalar()
        or 0
    )

    alertas_data = {
        "activas": total_alertas,
        "nuevas_24h": nuevas_24h,
        "recientes": [
            {"id": r.id, "tipo": r.tipo, "severidad": r.severidad, "descripcion": r.descripcion, "origen": r.origen}
            for r in alertas_rec
        ],
    }

    # 4. EPANET Model Stats
    nodos_count = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m"), {"m": m_id}).scalar() or 0
    tuberias_count = db.execute(text("SELECT COUNT(*) FROM pipes WHERE network_id = :m"), {"m": m_id}).scalar() or 0
    tanques_count = (
        db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = :m AND type = 'tank'"), {"m": m_id}).scalar()
        or 0
    )
    bombas_count = (
        db.execute(text("SELECT COUNT(*) FROM pipes WHERE network_id = :m AND type = 'pump'"), {"m": m_id}).scalar()
        or 0
    )

    presion_stats = db.execute(
        text("""
        SELECT AVG(pressure) as avg_p, MIN(pressure) as min_p, MAX(pressure) as max_p
        FROM simulation_results
        WHERE timestamp > NOW() - INTERVAL '24 hours'
          AND network_id = :m
    """),
        {"m": m_id},
    ).one()

    # F27b: "calibrado" solo con una calibración aprobada de esta red, y la última carga es la
    # última versión del modelo (F11), no la última simulación.
    calibrada = (
        db.execute(
            text("SELECT 1 FROM calibrations WHERE network_id = :m AND approved_at IS NOT NULL LIMIT 1"), {"m": m_id}
        ).first()
        is not None
    )
    ultima_carga = db.execute(
        text("SELECT max(created_at) FROM model_versions WHERE network_id = :m"), {"m": m_id}
    ).scalar()

    version_nombre = (
        db.execute(text("SELECT name AS nombre FROM networks WHERE id = :m"), {"m": m_id}).scalar() or f"Red {m_id}"
    )

    epanet_data = {
        "nodos": nodos_count,
        "tuberias": tuberias_count,
        "tanques": tanques_count,
        "bombas": bombas_count,
        "presion_media_mca": _numero(presion_stats.avg_p, 1),
        "rango_presion": {"min": _numero(presion_stats.min_p, 1), "max": _numero(presion_stats.max_p, 1)},
        "version": version_nombre,
        "calibrado": calibrada,
        "ultima_carga_inp": ultima_carga.isoformat() if ultima_carga else None,
    }

    # 5. Inteligencia Artificial (N-HiTS y STUMPY), F5: solo sobre
    # telemetría real. Sin metadatos ni datos: None ("Sin datos"), nunca 0.
    ia_precision_mape = None
    nhits_version = None
    nhits_mape = None

    ruta_meta = "/app/ia/modelos/global_nhits/metadatos.json"
    meta = {}
    if os.path.exists(ruta_meta):
        try:
            with open(ruta_meta) as f:
                meta = json.load(f)
                if "mape_val" in meta:
                    nhits_mape = round(float(meta["mape_val"]), 2)
                    ia_precision_mape = round(100.0 - nhits_mape, 1)
                if "version" in meta:
                    nhits_version = meta["version"]
        except OSError, ValueError, TypeError:
            # Metadatos del modelo ilegibles: se informa "Sin datos", no un valor supuesto
            logger.warning("Metadatos de N-HiTS ilegibles en %s", ruta_meta, exc_info=True)

    estado_ia = telemetria_ia.estado_telemetria(db, m_id)
    ultima_pred = db.execute(
        text("""
        SELECT MAX(timestamp) FROM demand_forecasts WHERE network_id = :m
    """),
        {"m": m_id},
    ).scalar()
    if not estado_ia["pronostico"]["disponible"]:
        ultima_pred = None  # sin telemetría no hay pronóstico vigente

    # Anomalías de la IA sobre telemetría real, por severidad (antes el
    # desglose se repartía con fracciones fijas del total).
    por_severidad = {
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
    deteccion_ok = estado_ia["deteccion"]["disponible"]
    # F24c (D-M2-11): hay lecturas aunque no alcancen para la detección, y pueden ser solo de
    # prueba (sembradas con muestras = -1): el panel lo dice en vez de "no llegan datos".
    presion = estado_ia["deteccion"]["presion"]
    origen_telemetria = db.execute(
        text("""
        SELECT COUNT(DISTINCT node_id) AS sensores,
               COALESCE(BOOL_OR(samples = -1), FALSE) AS prueba,
               COALESCE(BOOL_OR(samples >= 0), FALSE) AS reales
          FROM telemetry_averages
         WHERE network_id = :m AND window_start > NOW() - make_interval(days => :d)
    """),
        {"m": m_id, "d": telemetria_ia.DIAS_DETECCION},
    ).one()
    total_anomalias_7d = sum(por_severidad.values()) if deteccion_ok else None

    ia_data = {
        "nhits_version": nhits_version,
        "nhits_mape_7d": nhits_mape,
        "ultima_prediccion": ultima_pred.isoformat() if ultima_pred else None,
        "ia_sin_datos": ultima_pred is None and "mape_val" not in meta,
        "deteccion_disponible": deteccion_ok,
        "pronostico_disponible": estado_ia["pronostico"]["disponible"],
        "mensaje_sin_sensores": estado_ia["deteccion"]["mensaje"],
        "telemetria_sensores": int(origen_telemetria.sensores or 0),
        "telemetria_solo_prueba": bool(origen_telemetria.prueba and not origen_telemetria.reales),
        "telemetria_con_prueba": bool(origen_telemetria.prueba),
        "horas_presion": presion["horas_max"],
        "horas_requeridas_deteccion": presion["horas_requeridas"],
        "stumpy_anomalias_7d": total_anomalias_7d,
        "stumpy_breakdown": {
            "critical": por_severidad.get("critical", 0) + por_severidad.get("alta", 0),
            "warning": por_severidad.get("warning", 0),
            "info": por_severidad.get("info", 0),
        }
        if deteccion_ok
        else None,
    }

    return {
        "sin_datos": not balance_rows,
        "ianc_pct": ianc_pct,
        "ianc_delta": ianc_delta,
        "demanda_actual_lps": demanda_actual_lps,
        "demanda_tendencia": demanda_tendencia,
        "ia_precision_mape": ia_precision_mape,
        "modelo_epanet": epanet_data,
        "ia": ia_data,
        "balance": balance_data,
        "alertas": alertas_data,
    }


def linea_de_tiempo(db: Session, m_id: int, limite: int) -> dict[str, Any]:
    """Eventos recientes (simulaciones, anomalías, pronósticos y balances), el más reciente primero."""
    eventos: list[dict[str, Any]] = []
    # 1. Simulaciones recientes
    sims = db.execute(
        text("""
        SELECT id, status AS estado, created_at FROM simulations
        WHERE network_id = :m ORDER BY created_at DESC LIMIT :l
    """),
        {"m": m_id, "l": 5},
    ).fetchall()
    for s in sims:
        eventos.append(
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
        eventos.append(
            {
                "id": f"anom_{a.id}",
                "tipo": "stumpy",
                "mensaje": f"Anomalía en {a.nodo_id} detectada",
                "timestamp": a.timestamp.isoformat(),
                "metadata": f"Métrica: {a.metrica}",
            }
        )

    # 3. Predicciones N-HiTS (agrupamos por hora)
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
        eventos.append(
            {
                "id": f"pred_{i}",
                "tipo": "nhits",
                "mensaje": "Predicción de demanda N-HiTS generada",
                "timestamp": p.ts.isoformat(),
                "metadata": f"Para {p.nodos} nodos",
            }
        )

    # 4. Cálculos Balance
    balances = db.execute(
        text("""
        SELECT id, nrw_pct AS ianc_pct, timestamp FROM water_balance
        WHERE network_id = :m ORDER BY timestamp DESC LIMIT 3
    """),
        {"m": m_id},
    ).fetchall()
    for b in balances:
        eventos.append(
            {
                "id": f"bal_{b.id}",
                "tipo": "balance",
                "mensaje": "Balance hídrico diario recalculado",
                "timestamp": b.timestamp.isoformat(),
                "metadata": f"IANC: {float(b.ianc_pct):.1f}%" if b.ianc_pct is not None else "IANC: Sin datos",
            }
        )

    # Ordenar globalmente
    eventos.sort(key=lambda x: x["timestamp"], reverse=True)

    # Sin eventos reales: lista vacia honesta (el frontend muestra estado vacio).
    return {"eventos": eventos[:limite], "sin_datos": len(eventos) == 0}


_SERIE_SIMULACION_SQL = text("""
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


def series_simulacion(db: Session, m_id: int) -> dict[str, Any]:
    """Demanda total y presión mínima y media por hora de la última simulación (24 h).

    Es el modelo, no una medición: la respuesta lo dice en ``origen`` y la
    interfaz lo rotula "simulación". Sin simulación, ``sin_datos``.
    """
    filas = db.execute(_SERIE_SIMULACION_SQL, {"m": m_id}).all()
    if not filas:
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
        "horas": [f.timestamp.isoformat() for f in filas],
        "demanda_lps": [_r(f.demanda) for f in filas],
        "presion_min_mca": [_r(f.presion_min) for f in filas],
        "presion_media_mca": [_r(f.presion_media) for f in filas],
    }
