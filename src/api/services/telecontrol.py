# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Telecontrol SCADA: órdenes de operación de válvulas y su estado (F10a).

Antes vivía en ``api/routers/scada_control.py``. Hoy el telecontrol es un
**registro de órdenes**, no una actuación física (sección 1.2 del plan): una
orden se crea en ``pendiente_simulacion``, el worker simula su impacto y solo
una orden en ``simulacion_exitosa`` se puede aprobar. Aquí quedan esas reglas,
las consultas y el resumen que envía el WebSocket cada 5 s.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio
from core.tareas import encolar

logger = logging.getLogger(__name__)

ESTADOS_FINALES = ("ejecutado", "rechazado", "rollback")

_COLUMNAS = """
    c.id, c.valve_id AS valvula_id, c.requested_status AS estado_solicitado, c.status AS estado,
    c.is_high_risk AS riesgo_alto, c.affected_nodes AS nodos_afectados, c.max_negative_delta AS delta_max_negativo,
    c.prior_simulation AS simulacion_previa, c.rejection_reason AS motivo_rechazo,
    c.created_at AS creado_en, c.simulated_at AS simulado_en, c.executed_at AS ejecutado_en
"""


def _iso(valor: datetime | None) -> str | None:
    return valor.isoformat() if valor else None


def _simulacion(valor: Any) -> dict[str, Any] | None:
    """Simulación previa guardada como JSONB (o texto en bases antiguas)."""
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str):
        try:
            leido = json.loads(valor)
        except json.JSONDecodeError, TypeError:
            return None
        return leido if isinstance(leido, dict) else None
    return None


def _comando(r: Any) -> dict[str, Any]:
    return {
        "id": r[0],
        "valvula_id": r[1],
        "estado_solicitado": r[2],
        "estado": r[3],
        "riesgo_alto": r[4] or False,
        "nodos_afectados": r[5] or 0,
        "delta_max_negativo": float(r[6]) if r[6] is not None else None,
        "simulacion_previa": _simulacion(r[7]),
        "motivo_rechazo": r[8],
        "creado_en": _iso(r[9]),
        "simulado_en": _iso(r[10]),
        "ejecutado_en": _iso(r[11]),
    }


def solicitar(
    db: Session, valvula_id: str, estado: str, confirmar: bool, codigo_red: str, usuario: dict[str, Any]
) -> dict[str, Any]:
    """Registra la orden y encola su simulación previa; devuelve ``comando_id`` y ``creado_en``.

    Si el broker no responde, la orden queda en ``pendiente_simulacion`` (no se
    revierte) para reintentarla.
    """
    if not confirmar:
        raise ErrorDeDominio(400, "Debe confirmar la operación (confirmar: true)", error_code="SCADA_NOT_CONFIRMED")
    fila = db.execute(text("SELECT id, code AS codigo FROM networks WHERE code = :cod"), {"cod": codigo_red}).fetchone()
    if not fila:
        raise ErrorDeDominio(404, f"Red hidráulica '{codigo_red}' no encontrada", error_code="SCADA_RED_NOT_FOUND")
    red_id = fila[0]

    comando_id, creado_en = db.execute(
        text("""
            INSERT INTO scada_commands
                (valve_id, requested_status, status, user_id, network_id, created_at)
            VALUES
                (:valvula, :estado, 'pendiente_simulacion', :usuario, :red, NOW())
            RETURNING id, created_at AS creado_en
        """),
        {"valvula": valvula_id, "estado": estado, "usuario": usuario["id"], "red": red_id},
    ).one()
    db.commit()

    try:
        task_id = encolar(
            db,
            "api.tasks.scada_tasks.simular_antes_de_operar",
            tipo="telecontrol",
            referencia_id=comando_id,
            red_id=red_id,
            kwargs={
                "comando_id": comando_id,
                "valvula_id": valvula_id,
                "nuevo_estado": estado,
                "red_id": red_id,
                "red_codigo": codigo_red,
                "usuario_id": usuario["id"],
            },
        )
        logger.info(
            "SCADA: Comando %d creado, simulación encolada: task=%s valvula=%s → %s usuario=%s",
            comando_id,
            task_id,
            valvula_id,
            estado,
            usuario.get("username"),
        )
    except Exception as e:
        # La orden queda en pendiente_simulacion y se puede reintentar
        logger.error("SCADA: Error encolando simulación para comando %d: %s", comando_id, e, exc_info=True)
    return {"comando_id": comando_id, "creado_en": creado_en.isoformat() if creado_en else datetime.now().isoformat()}


def listar(db: Session, codigo_red: str, estado: str | None, limite: int) -> list[dict[str, Any]]:
    """Órdenes de la red, la más reciente primero."""
    consulta = f"SELECT {_COLUMNAS} FROM scada_commands c JOIN networks m ON c.network_id = m.id WHERE m.code = :codigo"
    params: dict[str, Any] = {"codigo": codigo_red, "limite": limite}
    if estado:
        consulta += " AND c.status = :estado"
        params["estado"] = estado
    consulta += " ORDER BY c.created_at DESC LIMIT :limite"
    return [_comando(r) for r in db.execute(text(consulta), params).fetchall()]


def obtener(db: Session, comando_id: int) -> dict[str, Any]:
    """Detalle de una orden con su simulación previa; 404 si no existe."""
    fila = db.execute(text(f"SELECT {_COLUMNAS} FROM scada_commands c WHERE c.id = :id"), {"id": comando_id}).fetchone()
    if not fila:
        raise ErrorDeDominio(404, f"Comando {comando_id} no encontrado", error_code="SCADA_CMD_NOT_FOUND")
    return _comando(fila)


def _estado(db: Session, comando_id: int) -> str:
    estado = db.execute(text("SELECT status AS estado FROM scada_commands WHERE id = :id"), {"id": comando_id}).scalar()
    if estado is None:
        raise ErrorDeDominio(404, "Comando no encontrado")
    return str(estado)


def aprobar(db: Session, comando_id: int, usuario: dict[str, Any]) -> dict[str, Any]:
    """
    Aprueba una orden en ``simulacion_exitosa`` y la registra (estado ``ejecutado`` en la base).

    No actúa sobre ningún equipo. El estado se comprueba en el mismo ``UPDATE`` (S0, P2-01): si otra
    persona aprueba o rechaza la orden a la vez, la segunda petición espera y no cambia nada.
    """
    cmd = db.execute(
        text("""
        UPDATE scada_commands SET status = 'ejecutado', executed_at = NOW()
         WHERE id = :id AND status = 'simulacion_exitosa'
        RETURNING valve_id AS valvula_id, requested_status AS estado_solicitado
    """),
        {"id": comando_id},
    ).fetchone()
    if not cmd:
        raise ErrorDeDominio(
            400,
            f"Comando en estado '{_estado(db, comando_id)}', solo se puede aprobar desde 'simulacion_exitosa'",
            error_code="SCADA_INVALID_STATE",
        )
    db.commit()
    logger.info(
        "SCADA: Orden %d aprobada y registrada: %s → %s por %s", comando_id, cmd[0], cmd[1], usuario.get("username")
    )
    return {"comando_id": comando_id, "valvula_id": cmd[0], "estado_solicitado": cmd[1]}


def rechazar(db: Session, comando_id: int, motivo: str, usuario: dict[str, Any]) -> None:
    """Rechaza una orden que aún no está en un estado final (atómico: ver `aprobar`)."""
    cmd = db.execute(
        text("""
        UPDATE scada_commands SET status = 'rechazado', rejection_reason = :motivo
         WHERE id = :id AND status <> ALL(:finales)
        RETURNING id
    """),
        {"id": comando_id, "motivo": motivo, "finales": list(ESTADOS_FINALES)},
    ).fetchone()
    if not cmd:
        raise ErrorDeDominio(400, f"Comando ya en estado final '{_estado(db, comando_id)}'")
    db.commit()
    logger.info("SCADA: Comando %d rechazado por %s: %s", comando_id, usuario.get("username"), motivo)


def datos_tiempo_real(db: Session, red_id: int) -> dict[str, Any]:
    """Resumen que envía el WebSocket: órdenes pendientes, alertas activas y última orden ejecutada.

    Un error de lectura no corta el WebSocket: se envía ``scada_error`` con un mensaje fijo y el detalle queda en el log.
    """
    try:
        pendientes = (
            db.execute(
                text("""
                SELECT COUNT(*) FROM scada_commands
                WHERE network_id = :mun AND status IN ('pendiente_simulacion', 'simulacion_exitosa')
            """),
                {"mun": red_id},
            ).scalar()
            or 0
        )
        # S0 (P1-01): antes se contaba en una tabla que no existe y siempre daba 0
        alertas = db.execute(
            text(
                "SELECT COUNT(*) FROM alerts WHERE network_id = :red AND is_active = TRUE AND acknowledged_at IS NULL"
            ),
            {"red": red_id},
        ).scalar_one()
        ultimo = db.execute(
            text("""
                SELECT valve_id AS valvula_id, requested_status AS estado_solicitado, executed_at AS ejecutado_en
                FROM scada_commands
                WHERE network_id = :mun AND status = 'ejecutado'
                ORDER BY executed_at DESC LIMIT 1
            """),
            {"mun": red_id},
        ).fetchone()
        return {
            "tipo": "scada_update",
            "red_id": red_id,
            "timestamp": datetime.now().isoformat(),
            "comandos_pendientes": pendientes,
            "alertas_activas": alertas,
            "ultimo_comando": {"valvula_id": ultimo[0], "estado": ultimo[1], "ejecutado_en": _iso(ultimo[2])}
            if ultimo
            else None,
        }
    except Exception as e:
        logger.error("SCADA WS: Error obteniendo datos RT: %s", e, exc_info=True)
        return {
            "tipo": "scada_error",
            "red_id": red_id,
            "error": "No fue posible consultar el estado del telecontrol",
            "timestamp": datetime.now().isoformat(),
        }
