# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
What needs attention in each module, for the launcher's shift board.

Rules:
- Read only, and every query runs under the caller's RLS: another organization's
  pending work is never counted.
- Nothing is invented. A module with nothing pending is simply not listed, a module
  without data says so (``no_data``), and one whose query fails is reported in
  ``unavailable`` instead of looking healthy.
- Each check only runs for the roles that can open that module.
- The board opens on every shift, so each check has its own short time limit and a
  slow or broken one does not take the others down.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, NamedTuple

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.schemas.modules import AttentionDetail, AttentionItem, AttentionLevel, ModuleAttention
from api.services import flow_zones, telemetria_resumen

logger = logging.getLogger(__name__)

CHECK_TIMEOUT_MS = 2000
MAX_DETAILS = 5
ALERT_NAMES = {
    "presion_baja": "Presión baja",
    "presion_alta": "Presión alta",
    "calidad": "Calidad del agua",
    "edad_agua": "Edad del agua",
    "demanda_anomala": "Demanda fuera de lo normal",
    "rotura_probable": "Rotura probable",
    "desviacion_telemetria": "Sensor distinto del modelo",
    "patron_atipico": "Patrón atípico",
}
SEVERITY_ORDER: dict[AttentionLevel, int] = {"alarm": 0, "warning": 1, "notice": 2, "no_data": 3}

ENGINEERING = frozenset({"admin", "ingeniero"})
FIELD_WORK = ENGINEERING | {"operador"}
MANAGEMENT = ENGINEERING | {"gerencia"}
EVERYONE = FIELD_WORK | {"gerencia"}


def _count_text(count: int, singular: str, plural: str) -> str:
    """'1 alerta sin atender' / '3 alertas sin atender'."""
    return f"{count} {singular if count == 1 else plural}"


def _decimal(value: Any, digits: int = 1) -> str:
    """Number with a decimal comma, as in the rest of the platform."""
    return f"{float(value):.{digits}f}".replace(".", ",")


def _join(*parts: str | None) -> str | None:
    return " · ".join(p for p in parts if p) or None


def _alert_note(alert: Any) -> str | None:
    """One short sentence; the full explanation of the alert is in its module."""
    extreme = {"presion_baja": "Baja", "presion_alta": "Sube"}.get(alert.tipo)
    if extreme and alert.valor_actual is not None and alert.umbral_utilizado is not None:
        return (
            f"{extreme} hasta {_decimal(alert.valor_actual)} mca; el límite es {_decimal(alert.umbral_utilizado)} mca."
        )
    return alert.descripcion


def _alerts(db: Session, module: str, network_id: int | None, origins: list[str]) -> AttentionItem | None:
    """Active alerts nobody has attended, severe ones first."""
    rows = db.execute(
        text("""
        SELECT a.type AS tipo, a.node_id AS nodo_id, a.description AS descripcion, a.current_value AS valor_actual,
               a.threshold_used AS umbral_utilizado, a.created_at, r.name AS network,
               COUNT(*) OVER () AS total,
               BOOL_OR(a.severity IN ('critical', 'alta')) OVER () AS severe
          FROM alerts a LEFT JOIN networks r ON r.id = a.network_id
         WHERE a.is_active AND a.acknowledged_at IS NULL AND a.severity <> 'info'
           AND a.origin = ANY(:origins)
           AND (CAST(:network AS integer) IS NULL OR a.network_id = :network)
         ORDER BY (a.severity IN ('critical', 'alta')) DESC, a.created_at DESC, a.id
         LIMIT :limit
    """),
        {"origins": origins, "network": network_id, "limit": MAX_DETAILS},
    ).all()
    if not rows:
        return None
    return AttentionItem(
        module=module,
        level="alarm" if rows[0].severe else "warning",
        count=rows[0].total,
        message=_count_text(rows[0].total, "alerta sin atender", "alertas sin atender"),
        details=[
            AttentionDetail(
                title=_join(ALERT_NAMES.get(r.tipo, r.tipo), r.nodo_id and f"nodo {r.nodo_id}") or r.tipo,
                note=_alert_note(r),
                network=r.network,
                since=r.created_at,
            )
            for r in rows
        ],
    )


def _map(db: Session, network_id: int | None) -> AttentionItem | None:
    return _alerts(db, "mapa", network_id, ["simulacion", "manual"])


def _anomalies(db: Session, network_id: int | None) -> AttentionItem | None:
    return _alerts(db, "stumpy", network_id, ["ia_telemetria"])


def _sensor_detail(sensor: dict[str, Any], network: str) -> AttentionDetail:
    unit, band = sensor["unidad"], sensor["banda"]
    if sensor["estado"] == "sin_conexion":
        note = "Sin lecturas recientes"
    else:
        side, limit = ("Por debajo", band["min"]) if sensor["estado"] == "bajo" else ("Por encima", band["max"])
        note = f"{_decimal(sensor['valor'])} {unit}. {side} de {_decimal(limit)} {unit}"
    return AttentionDetail(
        title=f"{sensor['nombre']} · nodo {sensor['nodo_id']}",
        note=note,
        network=network,
        since=sensor["ultima_lectura"],
    )


def _telemetry(db: Session, network_id: int | None) -> AttentionItem | None:
    """Same sensor status as the telemetry screen, so both always agree."""
    networks = db.execute(
        text("""
        SELECT id, name AS nombre FROM networks
         WHERE is_active AND (CAST(:network AS integer) IS NULL OR id = :network) ORDER BY id
    """),
        {"network": network_id},
    ).all()
    sensors = [(s, n.nombre) for n in networks for s in telemetria_resumen.resumen(db, n.id)["sensores"]]
    if not sensors:
        return AttentionItem(module="telemetria", level="no_data", message="Sin datos de sensores")
    out_of_band = [s for s in sensors if s[0]["estado"] in ("bajo", "alto")]
    out_of_band.sort(key=lambda s: s[0]["estado"] != "bajo")
    offline = [s for s in sensors if s[0]["estado"] == "sin_conexion"]
    pending = out_of_band or offline
    if not pending:
        return None
    return AttentionItem(
        module="telemetria",
        level="alarm" if pending[0][0]["estado"] == "bajo" else "warning",
        count=len(pending),
        message=_count_text(len(pending), "sensor fuera de banda", "sensores fuera de banda")
        if out_of_band
        else _count_text(len(pending), "sensor sin conexión", "sensores sin conexión"),
        details=[_sensor_detail(*s) for s in pending[:MAX_DETAILS]],
    )


def _remote_control(db: Session, network_id: int | None) -> AttentionItem | None:
    """Orders already simulated that wait for a person's decision."""
    rows = db.execute(
        text("""
        SELECT c.valve_id AS valvula_id, c.requested_status AS estado_solicitado, c.affected_nodes AS nodos_afectados,
               c.is_high_risk AS riesgo_alto, c.created_at AS creado_en,
               r.name AS network, COUNT(*) OVER () AS total, BOOL_OR(c.is_high_risk) OVER () AS high_risk
          FROM scada_commands c JOIN networks r ON r.id = c.network_id
         WHERE c.status IN ('simulacion_exitosa', 'pendiente_aprobacion')
           AND (CAST(:network AS integer) IS NULL OR c.network_id = :network)
         ORDER BY c.is_high_risk DESC NULLS LAST, c.created_at, c.id
         LIMIT :limit
    """),
        {"network": network_id, "limit": MAX_DETAILS},
    ).all()
    if not rows:
        return None
    return AttentionItem(
        module="telecontrol",
        level="warning" if rows[0].high_risk else "notice",
        count=rows[0].total,
        message=_count_text(rows[0].total, "orden por decidir", "órdenes por decidir"),
        details=[
            AttentionDetail(
                title=f"{'Cerrar' if r.estado_solicitado == 'closed' else 'Abrir'} la válvula {r.valvula_id}",
                note=_join(
                    "Riesgo alto" if r.riesgo_alto else None,
                    None
                    if r.nodos_afectados is None
                    else _count_text(r.nodos_afectados, "nodo afectado", "nodos afectados"),
                ),
                network=r.network,
                since=r.creado_en,
            )
            for r in rows
        ],
    )


def _visits(db: Session, network_id: int | None) -> AttentionItem | None:
    """Open visit plans: overdue ones are a warning, today's are only a notice (Colombian date)."""
    rows = db.execute(
        text("""
        SELECT p.name AS nombre, p.day, p.overdue, r.name AS network,
               COUNT(*) OVER (PARTITION BY p.overdue) AS total
          FROM (
            SELECT *, day < today AS overdue
              FROM (SELECT id, name, network_id, (visit_date AT TIME ZONE 'America/Bogota')::date AS day,
                           (NOW() AT TIME ZONE 'America/Bogota')::date AS today
                      FROM visit_plans WHERE status = 'abierto') plans
             WHERE day <= today
          ) p JOIN networks r ON r.id = p.network_id
         WHERE (CAST(:network AS integer) IS NULL OR p.network_id = :network)
         ORDER BY p.overdue DESC, p.day, p.id
         LIMIT :limit
    """),
        {"network": network_id, "limit": MAX_DETAILS},
    ).all()
    if not rows:
        return None
    overdue, total = rows[0].overdue, rows[0].total
    return AttentionItem(
        module="visitas",
        level="warning" if overdue else "notice",
        count=total,
        message=_count_text(total, "visita vencida sin cerrar", "visitas vencidas sin cerrar")
        if overdue
        else _count_text(total, "visita para hoy", "visitas para hoy"),
        details=[
            AttentionDetail(title=r.nombre, note=f"Programada para el {r.day:%d/%m/%Y}", network=r.network)
            for r in rows
            if r.overdue == overdue
        ],
    )


def _calibration(db: Session, network_id: int | None) -> AttentionItem | None:
    """Networks whose latest calibration left a validated candidate waiting for approval."""
    rows = db.execute(
        text("""
        SELECT r.name AS nombre, latest.mae_before AS mae_antes, latest.mae_after AS mae_despues,
               COUNT(*) OVER () AS total
          FROM (
            SELECT DISTINCT ON (network_id) network_id, status, approved_at, mae_before, mae_after
              FROM calibrations
             WHERE (CAST(:network AS integer) IS NULL OR network_id = :network)
             ORDER BY network_id, id DESC
        ) latest JOIN networks r ON r.id = latest.network_id
        WHERE latest.status = 'pendiente_aprobacion' AND latest.approved_at IS NULL
        ORDER BY r.name
        LIMIT :limit
    """),
        {"network": network_id, "limit": MAX_DETAILS},
    ).all()
    if not rows:
        return None
    pending = rows[0].total
    return AttentionItem(
        module="calibracion",
        level="notice",
        count=pending,
        message=_count_text(pending, "modelo calibrado por aprobar", "modelos calibrados por aprobar"),
        details=[
            AttentionDetail(
                title=r.nombre,
                note=None
                if r.mae_antes is None or r.mae_despues is None
                else f"Error medio: de {_decimal(r.mae_antes, 2)} a {_decimal(r.mae_despues, 2)} mca",
            )
            for r in rows
        ],
    )


def _flow_zones(db: Session, network_id: int | None) -> AttentionItem | None:
    """Same balance as the stretches panel. Without a tolerance nothing is called a loss."""
    networks = db.execute(
        text("""
        SELECT id, name AS nombre FROM networks r
         WHERE is_active AND (CAST(:network AS integer) IS NULL OR id = :network)
           AND EXISTS (SELECT 1 FROM flow_zones z WHERE z.network_id = r.id)
         ORDER BY id
    """),
        {"network": network_id},
    ).all()
    zones = [(z, n.nombre) for n in networks for z in flow_zones.balance(db, n.id)["zones"]]

    def item(states: tuple[str, ...], level: AttentionLevel, one: str, many: str) -> AttentionItem | None:
        chosen = [x for x in zones if x[0]["state"] in states]
        if not chosen:
            return None
        chosen.sort(key=lambda x: -abs(x[0]["last_24h"]["loss_lps"] or 0.0))
        return AttentionItem(
            module="balance",
            level=level,
            count=len(chosen),
            message=_count_text(len(chosen), one, many),
            details=[
                AttentionDetail(title=z["name"], note=_flow_zone_note(z), network=network)
                for z, network in chosen[:MAX_DETAILS]
            ],
        )

    return (
        item(("loss",), "warning", "tramo con pérdida", "tramos con pérdida")
        or item(("negative", "invalid"), "warning", "tramo por revisar", "tramos por revisar")
        or item(("no_data",), "no_data", "tramo sin datos completos", "tramos sin datos completos")
        or item(("no_tolerance",), "notice", "tramo sin tolerancia fijada", "tramos sin tolerancia fijada")
    )


def _flow_zone_note(zone: dict[str, Any]) -> str:
    total = zone["last_24h"]
    if zone["state"] == "invalid":
        note = str(zone["problem"])
    elif zone["state"] == "no_data":
        note = f"{total['hours_with_data']} de {total['hours']} horas con datos"
    elif zone["state"] == "negative":
        note = f"Sale más agua de la que entra: {_decimal(-total['loss_lps'])} L/s. Revise los medidores"
    else:
        word = "Pérdida" if zone["state"] == "loss" else "Diferencia"
        note = f"{word} de {_decimal(total['loss_lps'])} L/s en 24 horas"
    return f"{note} · datos de prueba" if zone["test_data"] else note


def _water_quality(db: Session, network_id: int | None) -> AttentionItem | None:
    has_results = db.execute(
        text("""
        SELECT EXISTS (
            SELECT 1 FROM quality_results WHERE (CAST(:network AS integer) IS NULL OR network_id = :network)
        )
    """),
        {"network": network_id},
    ).scalar_one()
    if has_results:
        return None
    return AttentionItem(module="calidad", level="no_data", message="Sin datos de cloro residual")


def _signature(db: Session, _network_id: int | None) -> AttentionItem | None:
    """Documents belong to the organization, not to one network."""
    rows = db.execute(
        text("""
        SELECT title AS titulo, created_at AS creado_en, COUNT(*) OVER () AS total
          FROM signed_documents WHERE status = 'pendiente_firma'
         ORDER BY created_at, id LIMIT :limit
    """),
        {"limit": MAX_DETAILS},
    ).all()
    if not rows:
        return None
    pending = rows[0].total
    return AttentionItem(
        module="firma",
        level="notice",
        count=pending,
        message=_count_text(pending, "documento por firmar", "documentos por firmar"),
        details=[AttentionDetail(title=r.titulo, since=r.creado_en) for r in rows],
    )


class Check(NamedTuple):
    """A module's check and the roles that can open that module."""

    module: str
    roles: frozenset[str]
    run: Callable[[Session, int | None], AttentionItem | None]


CHECKS: tuple[Check, ...] = (
    Check("mapa", EVERYONE, _map),
    Check("telemetria", EVERYONE, _telemetry),
    Check("stumpy", EVERYONE, _anomalies),
    Check("telecontrol", ENGINEERING, _remote_control),
    Check("visitas", FIELD_WORK, _visits),
    Check("calibracion", ENGINEERING, _calibration),
    Check("balance", EVERYONE, _flow_zones),
    Check("calidad", MANAGEMENT, _water_quality),
    Check("firma", ENGINEERING, _signature),
)


def module_attention(db: Session, role: str, network_id: int | None) -> ModuleAttention:
    """Pending work per module for ``role``, most severe first."""
    items: list[AttentionItem] = []
    unavailable: list[str] = []
    for check in CHECKS:
        if role not in check.roles:
            continue
        try:
            with db.begin_nested():  # a failed check must not abort the others' transaction
                db.execute(text("SELECT set_config('statement_timeout', :ms, TRUE)"), {"ms": str(CHECK_TIMEOUT_MS)})
                item = check.run(db, network_id)
        except SQLAlchemyError:
            logger.warning("Launcher check for module %s failed", check.module, exc_info=True)
            unavailable.append(check.module)
            continue
        if item is not None:
            items.append(item)
    items.sort(key=lambda item: SEVERITY_ORDER[item.level])
    return ModuleAttention(network_id=network_id, items=items, unavailable=unavailable)
