# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Operational alerts: filtered list, detail, manual creation and handling (F10a).

It used to live in the alerts router. Each alert in the list carries the real coordinates
of its node (null if it has no geometry) and the network filter always applies (week 1).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError, is_statement_timeout
from api.core.stored_json import to_api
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
        SELECT a.id, a.network_id, a.node_id, a.type, a.severity, a.description,
               a.created_at, a.acknowledged_at, a.acknowledged_by, a.suggested_action,
               a.current_value, a.threshold_used, a.origin, a.detail,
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
                "network_id": row.network_id,
                "node_id": row.node_id,
                "type": row.type,
                "severity": row.severity,
                "description": row.description,
                "created_at": row.created_at.isoformat(),
                "acknowledged_at": row.acknowledged_at.isoformat() if row.acknowledged_at else None,
                "acknowledged_by": row.acknowledged_by,
                "suggested_action": row.suggested_action,
                "current_value": float(row.current_value) if row.current_value is not None else None,
                "threshold_used": float(row.threshold_used) if row.threshold_used is not None else None,
                "origin": row.origin,
                "detail": to_api(row.detail),
                "lat": float(row.lat) if row.lat is not None else None,
                "lon": float(row.lon) if row.lon is not None else None,
            }
        )

    return {"alerts": alerts, "total": total, "limit": limit, "offset": offset}


def detail(db: Session, alert_id: int) -> dict[str, Any]:
    """Detail of an alert; 404 if it does not exist."""
    row = db.execute(
        text("""
        SELECT id, node_id, type, severity, description,
               created_at, acknowledged_at, acknowledged_by,
               suggested_action
        FROM alerts
        WHERE id = :aid
    """),
        {"aid": alert_id},
    ).fetchone()

    if not row:
        raise DomainError(404, f"Alerta {alert_id} no encontrada")

    return {
        "id": row.id,
        "node_id": row.node_id,
        "type": row.type,
        "severity": row.severity,
        "description": row.description,
        "created_at": row.created_at.isoformat(),
        "acknowledged_at": row.acknowledged_at.isoformat() if row.acknowledged_at else None,
        "acknowledged_by": row.acknowledged_by,
        "suggested_action": row.suggested_action,
    }


def create(db: Session, alert: AlertCreate, user: dict[str, Any]) -> dict[str, Any]:
    """Creates a manual alert (``source = 'manual'``); 500 if the database rejects it."""
    try:
        result = db.execute(
            text("""
            INSERT INTO alerts (node_id, type, severity, description, created_at, created_by, origin)
            VALUES (:nid, :type, :sev, :desc, NOW(), :user_id, 'manual')
            RETURNING id, created_at
        """),
            {
                "nid": alert.node_id,
                "type": alert.type,
                "sev": alert.severity,
                "desc": alert.description,
                "user_id": user["id"],
            },
        ).one()

        db.commit()

        new_id = result[0]
        created_at = result[1]

        return {
            "id": new_id,
            "message": "Alerta creada exitosamente",
            "created_at": created_at.isoformat(),
            "node_id": alert.node_id,
            "type": alert.type,
            "severity": alert.severity,
            "created_by": user["username"],
        }

    except Exception as e:
        db.rollback()
        if is_statement_timeout(e):
            raise  # 503 (api.core.problems)
        raise DomainError(500, f"Error creando alerta: {str(e)}") from e


def attend(db: Session, alert_id: int, update: AlertUpdate, user: dict[str, Any]) -> dict[str, Any]:
    """
    Marks the alert as handled; 404 if it does not exist and 400 if it already was.

    An alert of the leak detection (E1b) also stops being current: if the leak goes on, the detection opens
    another one. The other origins are deactivated by whoever creates them.
    """
    # Check that it exists
    alert = db.execute(
        text("""
        SELECT id, acknowledged_at FROM alerts WHERE id = :aid
    """),
        {"aid": alert_id},
    ).fetchone()

    if not alert:
        raise DomainError(404, f"Alerta {alert_id} no encontrada")

    if alert.acknowledged_at:
        raise DomainError(400, f"Alerta {alert_id} YA fue atendida el {alert.acknowledged_at.isoformat()}")

    # Actualizar
    db.execute(
        text("""
        UPDATE alerts
        SET acknowledged_at = COALESCE(:atend, NOW()),
            acknowledged_by = :por,
            suggested_action = :action,
            is_active = is_active AND origin <> 'analitica'
        WHERE id = :aid
    """),
        {
            "atend": update.acknowledged_at,
            "por": update.acknowledged_by or user.get("username"),
            "action": update.suggested_action,
            "aid": alert_id,
        },
    )

    db.commit()

    return {
        "message": "Alerta marcada como atendida",
        "alert_id": alert_id,
        "acknowledged_at": update.acknowledged_at.isoformat() if update.acknowledged_at else None,
        "acknowledged_by": update.acknowledged_by,
    }
