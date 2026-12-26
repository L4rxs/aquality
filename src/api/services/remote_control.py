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
from core.tracked_task import enqueue

logger = logging.getLogger(__name__)

FINAL_STATUSES = ("ejecutado", "rechazado", "rollback")

_COLUMNS = """
    c.id, c.valve_id AS valvula_id, c.requested_status AS estado_solicitado, c.status AS estado,
    c.is_high_risk AS riesgo_alto, c.affected_nodes AS nodos_afectados, c.max_negative_delta AS delta_max_negativo,
    c.prior_simulation AS simulacion_previa, c.rejection_reason AS motivo_rechazo,
    c.created_at AS creado_en, c.simulated_at AS simulado_en, c.executed_at AS ejecutado_en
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
        "valvula_id": r[1],
        "estado_solicitado": r[2],
        "estado": r[3],
        "riesgo_alto": r[4] or False,
        "nodos_afectados": r[5] or 0,
        "delta_max_negativo": float(r[6]) if r[6] is not None else None,
        "simulacion_previa": _simulation(r[7]),
        "motivo_rechazo": r[8],
        "creado_en": _iso(r[9]),
        "simulado_en": _iso(r[10]),
        "ejecutado_en": _iso(r[11]),
    }


def submit(
    db: Session, valve_id: str, status: str, confirm: bool, network_code: str, user: dict[str, Any]
) -> dict[str, Any]:
    """Records the order and enqueues its pre-simulation; returns ``command_id`` and ``created_at``.

    If the broker does not answer, the order stays in ``pendiente_simulacion`` (it is not rolled
    back) so it can be retried.
    """
    if not confirm:
        raise DomainError(400, "Debe confirmar la operación (confirmar: true)", error_code="SCADA_NOT_CONFIRMED")
    row = db.execute(
        text("SELECT id, code AS codigo FROM networks WHERE code = :cod"), {"cod": network_code}
    ).fetchone()
    if not row:
        raise DomainError(404, f"Red hidráulica '{network_code}' no encontrada", error_code="SCADA_RED_NOT_FOUND")
    network_id = row[0]

    command_id, created_at = db.execute(
        text("""
            INSERT INTO scada_commands
                (valve_id, requested_status, status, user_id, network_id, created_at)
            VALUES
                (:valvula, :estado, 'pendiente_simulacion', :usuario, :red, NOW())
            RETURNING id, created_at AS creado_en
        """),
        {"valvula": valve_id, "estado": status, "usuario": user["id"], "red": network_id},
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
    return {"comando_id": command_id, "creado_en": created_at.isoformat() if created_at else datetime.now().isoformat()}


def list_items(db: Session, network_code: str, status: str | None, limit: int) -> list[dict[str, Any]]:
    """Orders of the network, most recent first."""
    query = f"SELECT {_COLUMNS} FROM scada_commands c JOIN networks m ON c.network_id = m.id WHERE m.code = :codigo"
    params: dict[str, Any] = {"codigo": network_code, "limite": limit}
    if status:
        query += " AND c.status = :estado"
        params["estado"] = status
    query += " ORDER BY c.created_at DESC LIMIT :limite"
    return [_command(r) for r in db.execute(text(query), params).fetchall()]


def get(db: Session, command_id: int) -> dict[str, Any]:
    """Detail of an order with its pre-simulation; 404 if it does not exist."""
    row = db.execute(text(f"SELECT {_COLUMNS} FROM scada_commands c WHERE c.id = :id"), {"id": command_id}).fetchone()
    if not row:
        raise DomainError(404, f"Comando {command_id} no encontrado", error_code="SCADA_CMD_NOT_FOUND")
    return _command(row)


def _status(db: Session, command_id: int) -> str:
    status = db.execute(text("SELECT status AS estado FROM scada_commands WHERE id = :id"), {"id": command_id}).scalar()
    if status is None:
        raise DomainError(404, "Comando no encontrado")
    return str(status)


def approve(db: Session, command_id: int, user: dict[str, Any]) -> dict[str, Any]:
    """
    Approves an order in ``simulacion_exitosa`` and records it (status ``ejecutado`` in the database).

    It acts on no equipment. The status is checked in the same ``UPDATE`` (S0, P2-01): if someone
    else approves or rejects the order at the same time, the second request waits and changes
    nothing.
    """
    cmd = db.execute(
        text("""
        UPDATE scada_commands SET status = 'ejecutado', executed_at = NOW()
         WHERE id = :id AND status = 'simulacion_exitosa'
        RETURNING valve_id AS valvula_id, requested_status AS estado_solicitado
    """),
        {"id": command_id},
    ).fetchone()
    if not cmd:
        raise DomainError(
            400,
            f"Comando en estado '{_status(db, command_id)}', solo se puede aprobar desde 'simulacion_exitosa'",
            error_code="SCADA_INVALID_STATE",
        )
    db.commit()
    logger.info(
        "SCADA: Orden %d aprobada y registrada: %s → %s por %s", command_id, cmd[0], cmd[1], user.get("username")
    )
    return {"comando_id": command_id, "valvula_id": cmd[0], "estado_solicitado": cmd[1]}


def reject(db: Session, command_id: int, reason: str, user: dict[str, Any]) -> None:
    """Rejects an order that is not yet in a final status (atomic: see `approve`)."""
    cmd = db.execute(
        text("""
        UPDATE scada_commands SET status = 'rechazado', rejection_reason = :motivo
         WHERE id = :id AND status <> ALL(:finales)
        RETURNING id
    """),
        {"id": command_id, "motivo": reason, "finales": list(FINAL_STATUSES)},
    ).fetchone()
    if not cmd:
        raise DomainError(400, f"Comando ya en estado final '{_status(db, command_id)}'")
    db.commit()
    logger.info("SCADA: Comando %d rechazado por %s: %s", command_id, user.get("username"), reason)


def real_time_data(db: Session, network_id: int) -> dict[str, Any]:
    """Summary the WebSocket sends: pending orders, active alerts and last executed order.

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
                "SELECT COUNT(*) FROM alerts WHERE network_id = :red AND is_active = TRUE AND acknowledged_at IS NULL"
            ),
            {"red": network_id},
        ).scalar_one()
        last = db.execute(
            text("""
                SELECT valve_id AS valvula_id, requested_status AS estado_solicitado, executed_at AS ejecutado_en
                FROM scada_commands
                WHERE network_id = :mun AND status = 'ejecutado'
                ORDER BY executed_at DESC LIMIT 1
            """),
            {"mun": network_id},
        ).fetchone()
        return {
            "tipo": "scada_update",
            "red_id": network_id,
            "timestamp": datetime.now().isoformat(),
            "comandos_pendientes": pending,
            "alertas_activas": alerts,
            "ultimo_comando": {"valvula_id": last[0], "estado": last[1], "ejecutado_en": _iso(last[2])}
            if last
            else None,
        }
    except Exception as e:
        logger.error("SCADA WS: Error obteniendo datos RT: %s", e, exc_info=True)
        return {
            "tipo": "scada_error",
            "red_id": network_id,
            "error": "No fue posible consultar el estado del telecontrol",
            "timestamp": datetime.now().isoformat(),
        }
