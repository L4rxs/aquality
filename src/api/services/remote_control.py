# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""SCADA remote control: valve operation orders and their status (F10a).

It used to live in the SCADA router. Today the remote control is a **register of orders**,
not a physical action (section 1.2 of the plan): an order is created as
``pendiente_simulacion``, the worker simulates its impact and only an order in
``simulacion_exitosa`` can be approved. Here are those rules, the queries and the summary the
WebSocket sends every 5 s.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.stored_json import to_api
from core.tracked_task import enqueue

logger = logging.getLogger(__name__)

FINAL_STATUSES = ("orden_registrada", "rechazado", "rollback")

_COLUMNS = """
    c.id, c.valve_id, c.requested_status, c.status, c.is_high_risk, c.affected_nodes, c.max_negative_delta,
    c.prior_simulation, c.rejection_reason, c.created_at, c.simulated_at, c.recorded_at
"""


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _simulation(value: Any) -> dict[str, Any] | None:
    """Pre-simulation stored as JSONB (or text in old databases)."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError, TypeError:
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _command(r: Any) -> dict[str, Any]:
    return {
        "id": r[0],
        "valve_id": r[1],
        "requested_status": r[2],
        "status": r[3],
        "is_high_risk": r[4] or False,
        "affected_nodes": r[5] or 0,
        "max_negative_delta": float(r[6]) if r[6] is not None else None,
        "prior_simulation": to_api(_simulation(r[7])),
        "rejection_reason": r[8],
        "created_at": _iso(r[9]),
        "simulated_at": _iso(r[10]),
        "recorded_at": _iso(r[11]),
    }


def submit(
    db: Session, valve_id: str, status: str, confirm: bool, network_code: str, user: dict[str, Any]
) -> dict[str, Any]:
    """Records the order and enqueues its pre-simulation; returns ``command_id`` and ``created_at``.

    If the broker does not answer, the order stays in ``pendiente_simulacion`` (it is not rolled
    back) so it can be retried.
    """
    if not confirm:
        raise DomainError(400, "Debe confirmar la operación (confirm: true)", error_code="SCADA_NOT_CONFIRMED")
    row = db.execute(text("SELECT id, code FROM networks WHERE code = :cod"), {"cod": network_code}).fetchone()
    if not row:
        raise DomainError(404, f"Red hidráulica '{network_code}' no encontrada", error_code="SCADA_RED_NOT_FOUND")
    network_id = row[0]

    command_id, created_at = db.execute(
        text("""
            INSERT INTO scada_commands
                (valve_id, requested_status, status, user_id, network_id, created_at)
            VALUES
                (:valvula, :status, 'pendiente_simulacion', :user, :network, NOW())
            RETURNING id, created_at
        """),
        {"valvula": valve_id, "status": status, "user": user["id"], "network": network_id},
    ).one()
    db.commit()

    try:
        task_id = enqueue(
            db,
            "api.tasks.scada_tasks.simulate_before_operating",
            kind="telecontrol",
            reference_id=command_id,
            network_id=network_id,
            kwargs={
                "command_id": command_id,
                "valve_id": valve_id,
                "new_status": status,
                "network_id": network_id,
                "network_code": network_code,
                "user_id": user["id"],
            },
        )
        logger.info(
            "SCADA: Comando %d creado, simulación encolada: task=%s valvula=%s → %s usuario=%s",
            command_id,
            task_id,
            valve_id,
            status,
            user.get("username"),
        )
    except Exception as e:
        # The order stays in pendiente_simulacion and can be retried
        logger.error("SCADA: Error encolando simulación para comando %d: %s", command_id, e, exc_info=True)
    return {
        "command_id": command_id,
        "created_at": created_at.isoformat() if created_at else datetime.now().isoformat(),
    }


def list_items(db: Session, network_code: str, status: str | None, limit: int) -> list[dict[str, Any]]:
    """Orders of the network, most recent first."""
    query = f"SELECT {_COLUMNS} FROM scada_commands c JOIN networks m ON c.network_id = m.id WHERE m.code = :code"
    params: dict[str, Any] = {"code": network_code, "limit": limit}
    if status:
        query += " AND c.status = :status"
        params["status"] = status
    query += " ORDER BY c.created_at DESC LIMIT :limit"
    return [_command(r) for r in db.execute(text(query), params).fetchall()]


def get(db: Session, command_id: int) -> dict[str, Any]:
    """Detail of an order with its pre-simulation; 404 if it does not exist."""
    row = db.execute(text(f"SELECT {_COLUMNS} FROM scada_commands c WHERE c.id = :id"), {"id": command_id}).fetchone()
    if not row:
        raise DomainError(404, f"Comando {command_id} no encontrado", error_code="SCADA_CMD_NOT_FOUND")
    return _command(row)


def _status(db: Session, command_id: int) -> str:
    status = db.execute(text("SELECT status FROM scada_commands WHERE id = :id"), {"id": command_id}).scalar()
    if status is None:
        raise DomainError(404, "Comando no encontrado")
    return str(status)


def approve(db: Session, command_id: int, user: dict[str, Any], password: str) -> dict[str, Any]:
    """
    Approves an order in ``simulacion_exitosa`` and records it (status ``orden_registrada``).

    It acts on no equipment. E0a: it asks for the password again and stores who approved. The row stays
    locked from the status check to the ``UPDATE`` (S0, P2-01): if someone else approves or rejects the
    order at the same time, the second request waits and changes nothing.
    """
    from api.services.signature import reauthenticate

    cmd = db.execute(
        text("SELECT valve_id, requested_status, status FROM scada_commands WHERE id = :id FOR UPDATE"),
        {"id": command_id},
    ).fetchone()
    if not cmd:
        raise DomainError(404, "Comando no encontrado")
    if cmd[2] != "simulacion_exitosa":
        raise DomainError(
            400,
            f"Comando en estado '{cmd[2]}', solo se puede aprobar desde 'simulacion_exitosa'",
            error_code="SCADA_INVALID_STATE",
        )
    reauthenticate(db, user["id"], password, action="la aprobación de la orden")
    db.execute(
        text("""
        UPDATE scada_commands SET status = 'orden_registrada', recorded_at = NOW(), approved_by = :user
         WHERE id = :id
    """),
        {"id": command_id, "user": user["id"]},
    )
    db.commit()
    logger.info(
        "SCADA: Orden %d aprobada y registrada: %s → %s por %s", command_id, cmd[0], cmd[1], user.get("username")
    )
    return {"command_id": command_id, "valve_id": cmd[0], "requested_status": cmd[1]}


def reject(db: Session, command_id: int, reason: str, user: dict[str, Any]) -> None:
    """Rejects an order that is not yet in a final status (atomic: see `approve`)."""
    cmd = db.execute(
        text("""
        UPDATE scada_commands SET status = 'rechazado', rejection_reason = :reason
         WHERE id = :id AND status <> ALL(:finales)
        RETURNING id
    """),
        {"id": command_id, "reason": reason, "finales": list(FINAL_STATUSES)},
    ).fetchone()
    if not cmd:
        raise DomainError(400, f"Comando ya en estado final '{_status(db, command_id)}'")
    db.commit()
    logger.info("SCADA: Comando %d rechazado por %s: %s", command_id, user.get("username"), reason)


def real_time_data(db: Session, network_id: int) -> dict[str, Any]:
    """Summary the WebSocket sends: pending orders, active alerts and last recorded order.

    A read error does not cut the WebSocket: ``scada_error`` is sent with a fixed message and the
    detail goes to the log.
    """
    try:
        pending = (
            db.execute(
                text("""
                SELECT COUNT(*) FROM scada_commands
                WHERE network_id = :mun AND status IN ('pendiente_simulacion', 'simulacion_exitosa')
            """),
                {"mun": network_id},
            ).scalar()
            or 0
        )
        # S0 (P1-01): it used to count in a table that does not exist and always gave 0
        alerts = db.execute(
            text(
                "SELECT COUNT(*) FROM alerts WHERE network_id = :network AND is_active = TRUE AND acknowledged_at IS NULL"
            ),
            {"network": network_id},
        ).scalar_one()
        last = db.execute(
            text("""
                SELECT valve_id, requested_status, recorded_at
                FROM scada_commands
                WHERE network_id = :mun AND status = 'orden_registrada'
                ORDER BY recorded_at DESC LIMIT 1
            """),
            {"mun": network_id},
        ).fetchone()
        return {
            "type": "scada_update",
            "network_id": network_id,
            "timestamp": datetime.now().isoformat(),
            "pending_commands": pending,
            "active_alerts": alerts,
            "last_command": {"valve_id": last[0], "status": last[1], "recorded_at": _iso(last[2])} if last else None,
        }
    except Exception as e:
        logger.error("SCADA WS: Error obteniendo datos RT: %s", e, exc_info=True)
        return {
            "type": "scada_error",
            "network_id": network_id,
            "error": "No fue posible consultar el estado del telecontrol",
            "timestamp": datetime.now().isoformat(),
        }
