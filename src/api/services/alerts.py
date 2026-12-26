# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Operational alerts: filtered list, detail, manual creation and handling (F10a).

It used to live in the alerts router. Each alert in the list carries the real coordinates
of its node (null if it has no geometry) and the network filter always applies (week 1).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.schemas.alerts import AlertCreate, AlertUpdate


def list_items(
    db: Session,
    *,
    severity: str | None,
    kind: str | None,
    acknowledged: bool | None,
    network_id: int | None,
    active: bool | None,
    source: str | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Paginated alerts, most recent first, with the total that matches the filters."""
    filters = ""
    params: dict[str, Any] = {"limit": limit, "offset": offset}

    if severity:
        filters += " AND a.severity = :sev"
        params["sev"] = severity
    if kind:
        filters += " AND a.type = :tip"
        params["tip"] = kind
    if network_id is not None:
        filters += " AND a.network_id = :mid"
        params["mid"] = network_id
    if active is not None:
        filters += " AND a.is_active = :act"
        params["act"] = active
    if source:
        filters += " AND a.origin = :ori"
        params["ori"] = source
    if acknowledged is not None:
        filters += " AND a.acknowledged_at IS NOT NULL" if acknowledged else " AND a.acknowledged_at IS NULL"

    rows = db.execute(
        text(f"""
        SELECT a.id, a.network_id AS red_id, a.node_id AS nodo_id, a.type AS tipo, a.severity AS severidad, a.description AS descripcion,
               a.created_at, a.acknowledged_at AS atendida_en, a.acknowledged_by AS atendida_por, a.suggested_action AS accion_sugerida,
               a.current_value AS valor_actual, a.threshold_used AS umbral_utilizado, a.origin AS origen, a.detail AS detalle,
               ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
        FROM alerts a
        LEFT JOIN nodes n ON n.network_id = a.network_id AND n.id = a.node_id
        WHERE 1=1 {filters}
        ORDER BY a.created_at DESC LIMIT :limit OFFSET :offset
    """),
        params,
    ).fetchall()

    count_params = {k: v for k, v in params.items() if k not in ("limit", "offset")}
    total = db.execute(text(f"SELECT COUNT(*) FROM alerts a WHERE 1=1 {filters}"), count_params).scalar()

    alerts = []
    for row in rows:
        alerts.append(
            {
                "id": row.id,
                "red_id": row.red_id,
                "nodo_id": row.nodo_id,
                "tipo": row.tipo,
                "severidad": row.severidad,
                "descripcion": row.descripcion,
                "created_at": row.created_at.isoformat(),
                "atendida_en": row.atendida_en.isoformat() if row.atendida_en else None,
                "atendida_por": row.atendida_por,
                "accion_sugerida": row.accion_sugerida,
                "valor_actual": float(row.valor_actual) if row.valor_actual is not None else None,
                "umbral_utilizado": float(row.umbral_utilizado) if row.umbral_utilizado is not None else None,
                "origen": row.origen,
                "detalle": row.detalle,
                "lat": float(row.lat) if row.lat is not None else None,
                "lon": float(row.lon) if row.lon is not None else None,
            }
        )

    return {"alertas": alerts, "total": total, "limit": limit, "offset": offset}


def detail(db: Session, alert_id: int) -> dict[str, Any]:
    """Detail of an alert; 404 if it does not exist."""
    row = db.execute(
        text("""
        SELECT id, node_id AS nodo_id, type AS tipo, severity AS severidad, description AS descripcion,
               created_at, acknowledged_at AS atendida_en, acknowledged_by AS atendida_por,
               suggested_action AS accion_sugerida
        FROM alerts
        WHERE id = :aid
    """),
        {"aid": alert_id},
    ).fetchone()

    if not row:
        raise DomainError(404, f"Alerta {alert_id} no encontrada")

    return {
        "id": row.id,
        "nodo_id": row.nodo_id,
        "tipo": row.tipo,
        "severidad": row.severidad,
        "descripcion": row.descripcion,
        "created_at": row.created_at.isoformat(),
        "atendida_en": row.atendida_en.isoformat() if row.atendida_en else None,
        "atendida_por": row.atendida_por,
        "accion_sugerida": row.accion_sugerida,
    }


def create(db: Session, alert: AlertCreate, user: dict[str, Any]) -> dict[str, Any]:
    """Creates a manual alert (``source = 'manual'``); 500 if the database rejects it."""
    try:
        result = db.execute(
            text("""
            INSERT INTO alerts (node_id, type, severity, description, created_at, created_by, origin)
            VALUES (:nid, :tipo, :sev, :desc, NOW(), :user_id, 'manual')
            RETURNING id, created_at
        """),
            {
                "nid": alert.nodo_id,
                "tipo": alert.tipo,
                "sev": alert.severidad,
                "desc": alert.descripcion,
                "user_id": user["id"],
            },
        ).one()

        db.commit()

        new_id = result[0]
        created_at = result[1]

        return {
            "id": new_id,
            "mensaje": "Alerta creada exitosamente",
            "created_at": created_at.isoformat(),
            "nodo_id": alert.nodo_id,
            "tipo": alert.tipo,
            "severidad": alert.severidad,
            "creado_por": user["username"],
        }

    except Exception as e:
        db.rollback()
        raise DomainError(500, f"Error creando alerta: {str(e)}") from e


def attend(db: Session, alert_id: int, update: AlertUpdate, user: dict[str, Any]) -> dict[str, Any]:
    """Marks the alert as handled; 404 if it does not exist and 400 if it already was."""
    # Check that it exists
    alert = db.execute(
        text("""
        SELECT id, acknowledged_at AS atendida_en FROM alerts WHERE id = :aid
    """),
        {"aid": alert_id},
    ).fetchone()

    if not alert:
        raise DomainError(404, f"Alerta {alert_id} no encontrada")

    if alert.atendida_en:
        raise DomainError(400, f"Alerta {alert_id} YA fue atendida el {alert.atendida_en.isoformat()}")

    # Actualizar
    db.execute(
        text("""
        UPDATE alerts
        SET acknowledged_at = COALESCE(:atend, NOW()),
            acknowledged_by = :por,
            suggested_action = :accion
        WHERE id = :aid
    """),
        {
            "atend": update.atendida_en,
            "por": update.atendida_por or user.get("username"),
            "accion": update.accion_sugerida,
            "aid": alert_id,
        },
    )

    db.commit()

    return {
        "mensaje": "Alerta marcada como atendida",
        "alerta_id": alert_id,
        "atendida_en": update.atendida_en.isoformat() if update.atendida_en else None,
        "atendida_por": update.atendida_por,
    }
