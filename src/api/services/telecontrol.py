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

logger = logging.getLogger(__name__)

ESTADOS_FINALES = ("ejecutado", "rechazado", "rollback")

_COLUMNAS = """
    c.id, c.valvula_id, c.estado_solicitado, c.estado,
    c.riesgo_alto, c.nodos_afectados, c.delta_max_negativo,
    c.simulacion_previa, c.motivo_rechazo,
    c.creado_en, c.simulado_en, c.ejecutado_en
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
        except (json.JSONDecodeError, TypeError):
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
    fila = db.execute(text("SELECT id, codigo FROM municipios WHERE codigo = :cod"), {"cod": codigo_red}).fetchone()
    if not fila:
        raise ErrorDeDominio(
            404, f"Red hidráulica '{codigo_red}' no encontrada", error_code="SCADA_MUNICIPIO_NOT_FOUND"
        )
    red_id = fila[0]

    comando_id, creado_en = db.execute(
        text("""
            INSERT INTO comandos_scada
                (valvula_id, estado_solicitado, estado, usuario_id, municipio_id, creado_en)
            VALUES
                (:valvula, :estado, 'pendiente_simulacion', :usuario, :municipio, NOW())
            RETURNING id, creado_en
        """),
        {"valvula": valvula_id, "estado": estado, "usuario": usuario["id"], "municipio": red_id},
    ).one()
    db.commit()

    try:
        from core.celery_app import celery_app

        task = celery_app.send_task(
            "api.tasks.scada_tasks.simular_antes_de_operar",
            kwargs={
                "comando_id": comando_id,
                "valvula_id": valvula_id,
                "nuevo_estado": estado,
                "municipio_id": red_id,
                "municipio_codigo": codigo_red,
                "usuario_id": usuario["id"],
            },
        )
        logger.info(
            "SCADA: Comando %d creado, simulación encolada: task=%s valvula=%s → %s usuario=%s",
            comando_id,
            task.id,
            valvula_id,
            estado,
            usuario.get("username"),
        )
    except Exception as e:
        # La orden queda en pendiente_simulacion y se puede reintentar
        logger.error("SCADA: Error encolando simulación para comando %d: %s", comando_id, e, exc_info=True)
    return {"comando_id": comando_id, "creado_en": creado_en.isoformat() if creado_en else datetime.now().isoformat()}


def listar(db: Session, codigo_red: str, estado: str | None, limite: int) -> list[dict[str, Any]]:
    """Órdenes de la red, la más reciente primero; lista vacía si la tabla no existe."""
    tabla_existe = db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = 'public' AND table_name = 'comandos_scada'
            )
        """)
    ).scalar()
    if not tabla_existe:
        return []
    consulta = (
        f"SELECT {_COLUMNAS} FROM comandos_scada c JOIN municipios m ON c.municipio_id = m.id WHERE m.codigo = :codigo"
    )
    params: dict[str, Any] = {"codigo": codigo_red, "limite": limite}
    if estado:
        consulta += " AND c.estado = :estado"
        params["estado"] = estado
    consulta += " ORDER BY c.creado_en DESC LIMIT :limite"
    return [_comando(r) for r in db.execute(text(consulta), params).fetchall()]


def obtener(db: Session, comando_id: int) -> dict[str, Any]:
    """Detalle de una orden con su simulación previa; 404 si no existe."""
    fila = db.execute(text(f"SELECT {_COLUMNAS} FROM comandos_scada c WHERE c.id = :id"), {"id": comando_id}).fetchone()
    if not fila:
        raise ErrorDeDominio(404, f"Comando {comando_id} no encontrado", error_code="SCADA_CMD_NOT_FOUND")
    return _comando(fila)


def aprobar(db: Session, comando_id: int, usuario: dict[str, Any]) -> dict[str, Any]:
    """Aprueba una orden en ``simulacion_exitosa`` y la registra como ``ejecutado``."""
    cmd = db.execute(
        text("SELECT id, estado, valvula_id, estado_solicitado FROM comandos_scada WHERE id = :id"),
        {"id": comando_id},
    ).fetchone()
    if not cmd:
        raise ErrorDeDominio(404, "Comando no encontrado")
    if cmd[1] != "simulacion_exitosa":
        raise ErrorDeDominio(
            400,
            f"Comando en estado '{cmd[1]}', solo se puede aprobar desde 'simulacion_exitosa'",
            error_code="SCADA_INVALID_STATE",
        )
    db.execute(
        text("UPDATE comandos_scada SET estado = 'ejecutado', ejecutado_en = NOW() WHERE id = :id"),
        {"id": comando_id},
    )
    db.commit()
    logger.info(
        "SCADA: Comando %d aprobado y ejecutado: %s → %s por %s", comando_id, cmd[2], cmd[3], usuario.get("username")
    )
    return {"comando_id": comando_id, "valvula_id": cmd[2], "estado_solicitado": cmd[3]}


def rechazar(db: Session, comando_id: int, motivo: str, usuario: dict[str, Any]) -> None:
    """Rechaza una orden que aún no está en un estado final."""
    cmd = db.execute(text("SELECT id, estado FROM comandos_scada WHERE id = :id"), {"id": comando_id}).fetchone()
    if not cmd:
        raise ErrorDeDominio(404, "Comando no encontrado")
    if cmd[1] in ESTADOS_FINALES:
        raise ErrorDeDominio(400, f"Comando ya en estado final '{cmd[1]}'")
    db.execute(
        text("UPDATE comandos_scada SET estado = 'rechazado', motivo_rechazo = :motivo WHERE id = :id"),
        {"id": comando_id, "motivo": motivo},
    )
    db.commit()
    logger.info("SCADA: Comando %d rechazado por %s: %s", comando_id, usuario.get("username"), motivo)


def datos_tiempo_real(db: Session, red_id: int) -> dict[str, Any]:
    """Resumen que envía el WebSocket: órdenes pendientes, alertas activas y última orden ejecutada.

    Un error de lectura no corta el WebSocket: se envía ``scada_error`` con el mensaje.
    """
    try:
        pendientes = (
            db.execute(
                text("""
                SELECT COUNT(*) FROM comandos_scada
                WHERE municipio_id = :mun AND estado IN ('pendiente_simulacion', 'simulacion_exitosa')
            """),
                {"mun": red_id},
            ).scalar()
            or 0
        )
        alertas = 0
        if db.execute(
            text("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_name = 'alertas_anomalia'
                )
            """)
        ).scalar():
            alertas = (
                db.execute(
                    text("SELECT COUNT(*) FROM alertas_anomalia WHERE municipio_id = :mun AND atendida = FALSE"),
                    {"mun": red_id},
                ).scalar()
                or 0
            )
        ultimo = db.execute(
            text("""
                SELECT valvula_id, estado_solicitado, ejecutado_en
                FROM comandos_scada
                WHERE municipio_id = :mun AND estado = 'ejecutado'
                ORDER BY ejecutado_en DESC LIMIT 1
            """),
            {"mun": red_id},
        ).fetchone()
        return {
            "tipo": "scada_update",
            "municipio_id": red_id,
            "timestamp": datetime.now().isoformat(),
            "comandos_pendientes": pendientes,
            "alertas_activas": alertas,
            "ultimo_comando": {"valvula_id": ultimo[0], "estado": ultimo[1], "ejecutado_en": _iso(ultimo[2])}
            if ultimo
            else None,
        }
    except Exception as e:
        logger.error("SCADA WS: Error obteniendo datos RT: %s", e, exc_info=True)
        return {"tipo": "scada_error", "municipio_id": red_id, "error": str(e), "timestamp": datetime.now().isoformat()}
