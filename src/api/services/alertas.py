# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Alertas operativas: consulta con filtros, detalle, creación manual y atención (F10a).

Antes vivía en ``api/routers/alertas.py``. Cada alerta del listado lleva las
coordenadas reales de su nodo (null si no tiene geometría) y el filtro por red
se aplica siempre (Semana 1).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errores import ErrorDeDominio
from api.schemas.alertas import AlertaCreate, AlertaUpdate


def listar(
    db: Session,
    *,
    severidad: str | None,
    tipo: str | None,
    atendida: bool | None,
    red_id: int | None,
    activa: bool | None,
    origen: str | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    """Alertas paginadas, la más reciente primero, con el total que cumple los filtros."""
    filtros = ""
    params: dict[str, Any] = {"limit": limit, "offset": offset}

    if severidad:
        filtros += " AND a.severity = :sev"
        params["sev"] = severidad
    if tipo:
        filtros += " AND a.type = :tip"
        params["tip"] = tipo
    if red_id is not None:
        filtros += " AND a.network_id = :mid"
        params["mid"] = red_id
    if activa is not None:
        filtros += " AND a.is_active = :act"
        params["act"] = activa
    if origen:
        filtros += " AND a.origin = :ori"
        params["ori"] = origen
    if atendida is not None:
        filtros += " AND a.acknowledged_at IS NOT NULL" if atendida else " AND a.acknowledged_at IS NULL"

    rows = db.execute(
        text(f"""
        SELECT a.id, a.network_id AS red_id, a.node_id AS nodo_id, a.type AS tipo, a.severity AS severidad, a.description AS descripcion,
               a.created_at, a.acknowledged_at AS atendida_en, a.acknowledged_by AS atendida_por, a.suggested_action AS accion_sugerida,
               a.current_value AS valor_actual, a.threshold_used AS umbral_utilizado, a.origin AS origen, a.detail AS detalle,
               ST_Y(n.geom) AS lat, ST_X(n.geom) AS lon
        FROM alerts a
        LEFT JOIN nodes n ON n.network_id = a.network_id AND n.id = a.node_id
        WHERE 1=1 {filtros}
        ORDER BY a.created_at DESC LIMIT :limit OFFSET :offset
    """),
        params,
    ).fetchall()

    count_params = {k: v for k, v in params.items() if k not in ("limit", "offset")}
    total = db.execute(text(f"SELECT COUNT(*) FROM alerts a WHERE 1=1 {filtros}"), count_params).scalar()

    alertas = []
    for row in rows:
        alertas.append(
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

    return {"alertas": alertas, "total": total, "limit": limit, "offset": offset}


def detalle(db: Session, alerta_id: int) -> dict[str, Any]:
    """Detalle de una alerta; 404 si no existe."""
    row = db.execute(
        text("""
        SELECT id, node_id AS nodo_id, type AS tipo, severity AS severidad, description AS descripcion,
               created_at, acknowledged_at AS atendida_en, acknowledged_by AS atendida_por,
               suggested_action AS accion_sugerida
        FROM alerts
        WHERE id = :aid
    """),
        {"aid": alerta_id},
    ).fetchone()

    if not row:
        raise ErrorDeDominio(404, f"Alerta {alerta_id} no encontrada")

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


def crear(db: Session, alerta: AlertaCreate, usuario: dict[str, Any]) -> dict[str, Any]:
    """Crea una alerta manual (``origen = 'manual'``); 500 si la base la rechaza."""
    try:
        result = db.execute(
            text("""
            INSERT INTO alerts (node_id, type, severity, description, created_at, created_by, origin)
            VALUES (:nid, :tipo, :sev, :desc, NOW(), :user_id, 'manual')
            RETURNING id, created_at
        """),
            {
                "nid": alerta.nodo_id,
                "tipo": alerta.tipo,
                "sev": alerta.severidad,
                "desc": alerta.descripcion,
                "user_id": usuario["id"],
            },
        ).one()

        db.commit()

        new_id = result[0]
        created_at = result[1]

        return {
            "id": new_id,
            "mensaje": "Alerta creada exitosamente",
            "created_at": created_at.isoformat(),
            "nodo_id": alerta.nodo_id,
            "tipo": alerta.tipo,
            "severidad": alerta.severidad,
            "creado_por": usuario["username"],
        }

    except Exception as e:
        db.rollback()
        raise ErrorDeDominio(500, f"Error creando alerta: {str(e)}") from e


def atender(db: Session, alerta_id: int, update: AlertaUpdate, usuario: dict[str, Any]) -> dict[str, Any]:
    """Marca la alerta como atendida; 404 si no existe y 400 si ya estaba atendida."""
    # Verificar que existe
    alerta = db.execute(
        text("""
        SELECT id, acknowledged_at AS atendida_en FROM alerts WHERE id = :aid
    """),
        {"aid": alerta_id},
    ).fetchone()

    if not alerta:
        raise ErrorDeDominio(404, f"Alerta {alerta_id} no encontrada")

    if alerta.atendida_en:
        raise ErrorDeDominio(400, f"Alerta {alerta_id} YA fue atendida el {alerta.atendida_en.isoformat()}")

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
            "por": update.atendida_por or usuario.get("username"),
            "accion": update.accion_sugerida,
            "aid": alerta_id,
        },
    )

    db.commit()

    return {
        "mensaje": "Alerta marcada como atendida",
        "alerta_id": alerta_id,
        "atendida_en": update.atendida_en.isoformat() if update.atendida_en else None,
        "atendida_por": update.atendida_por,
    }
