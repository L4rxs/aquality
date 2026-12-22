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
from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.schemas.modules import AttentionItem, AttentionLevel, ModuleAttention
from api.services import telemetria_resumen

logger = logging.getLogger(__name__)

CHECK_TIMEOUT_MS = 2000
SEVERITY_ORDER: dict[AttentionLevel, int] = {"alarm": 0, "warning": 1, "notice": 2, "no_data": 3}

ENGINEERING = frozenset({"admin", "ingeniero"})
FIELD_WORK = ENGINEERING | {"operador"}
MANAGEMENT = ENGINEERING | {"gerencia"}
EVERYONE = FIELD_WORK | {"gerencia"}


def _count_text(count: int, singular: str, plural: str) -> str:
    """'1 alerta sin atender' / '3 alertas sin atender'."""
    return f"{count} {singular if count == 1 else plural}"


def _open_alerts(db: Session, network_id: int | None, origins: list[str]) -> tuple[int, int]:
    """Active alerts nobody has attended, as (total, severe)."""
    row = db.execute(
        text("""
        SELECT COUNT(*) AS total,
               COUNT(*) FILTER (WHERE severidad IN ('critical', 'alta')) AS severe
          FROM alertas
         WHERE activa AND atendida_en IS NULL AND severidad <> 'info'
           AND origen = ANY(:origins)
           AND (CAST(:network AS integer) IS NULL OR red_id = :network)
    """),
        {"origins": origins, "network": network_id},
    ).one()
    return int(row.total), int(row.severe)


def _alerts_item(module: str, total: int, severe: int) -> AttentionItem | None:
    if not total:
        return None
    return AttentionItem(
        module=module,
        level="alarm" if severe else "warning",
        count=total,
        message=_count_text(total, "alerta sin atender", "alertas sin atender"),
    )


def _map(db: Session, network_id: int | None) -> AttentionItem | None:
    return _alerts_item("mapa", *_open_alerts(db, network_id, ["simulacion", "manual"]))


def _anomalies(db: Session, network_id: int | None) -> AttentionItem | None:
    return _alerts_item("stumpy", *_open_alerts(db, network_id, ["ia_telemetria"]))


def _telemetry(db: Session, network_id: int | None) -> AttentionItem | None:
    """Same sensor status as the telemetry screen, so both always agree."""
    networks = (
        [network_id]
        if network_id is not None
        else list(db.execute(text("SELECT id FROM redes WHERE activo")).scalars())
    )
    states = [s["estado"] for network in networks for s in telemetria_resumen.resumen(db, network)["sensores"]]
    if not states:
        return AttentionItem(module="telemetria", level="no_data", message="Sin datos de sensores")
    out_of_band = sum(state in ("bajo", "alto") for state in states)
    offline = states.count("sin_conexion")
    if out_of_band:
        return AttentionItem(
            module="telemetria",
            level="alarm" if "bajo" in states else "warning",
            count=out_of_band,
            message=_count_text(out_of_band, "sensor fuera de banda", "sensores fuera de banda"),
        )
    if offline:
        return AttentionItem(
            module="telemetria",
            level="warning",
            count=offline,
            message=_count_text(offline, "sensor sin conexión", "sensores sin conexión"),
        )
    return None


def _remote_control(db: Session, network_id: int | None) -> AttentionItem | None:
    """Orders already simulated that wait for a person's decision."""
    row = db.execute(
        text("""
        SELECT COUNT(*) AS total, COALESCE(BOOL_OR(riesgo_alto), FALSE) AS high_risk
          FROM comandos_scada
         WHERE estado IN ('simulacion_exitosa', 'pendiente_aprobacion')
           AND (CAST(:network AS integer) IS NULL OR red_id = :network)
    """),
        {"network": network_id},
    ).one()
    if not row.total:
        return None
    return AttentionItem(
        module="telecontrol",
        level="warning" if row.high_risk else "notice",
        count=row.total,
        message=_count_text(row.total, "orden por decidir", "órdenes por decidir"),
    )


def _visits(db: Session, network_id: int | None) -> AttentionItem | None:
    """Open visit plans: overdue ones are a warning, today's are only a notice."""
    row = db.execute(
        text("""
        SELECT COUNT(*) FILTER (WHERE fecha_visita < today) AS overdue,
               COUNT(*) FILTER (WHERE fecha_visita = today) AS due_today
          FROM planes_visita, (SELECT (NOW() AT TIME ZONE 'America/Bogota')::date AS today) d
         WHERE estado = 'abierto'
           AND (CAST(:network AS integer) IS NULL OR red_id = :network)
    """),
        {"network": network_id},
    ).one()
    if row.overdue:
        return AttentionItem(
            module="visitas",
            level="warning",
            count=row.overdue,
            message=_count_text(row.overdue, "visita vencida sin cerrar", "visitas vencidas sin cerrar"),
        )
    if row.due_today:
        return AttentionItem(
            module="visitas",
            level="notice",
            count=row.due_today,
            message=_count_text(row.due_today, "visita para hoy", "visitas para hoy"),
        )
    return None


def _calibration(db: Session, network_id: int | None) -> AttentionItem | None:
    """Networks whose latest calibration left a validated candidate waiting for approval."""
    pending = db.execute(
        text("""
        SELECT COUNT(*) FROM (
            SELECT DISTINCT ON (red_id) estado, aprobado_en
              FROM calibraciones
             WHERE (CAST(:network AS integer) IS NULL OR red_id = :network)
             ORDER BY red_id, id DESC
        ) latest
        WHERE estado = 'pendiente_aprobacion' AND aprobado_en IS NULL
    """),
        {"network": network_id},
    ).scalar_one()
    if not pending:
        return None
    return AttentionItem(
        module="calibracion",
        level="notice",
        count=pending,
        message=_count_text(pending, "modelo calibrado por aprobar", "modelos calibrados por aprobar"),
    )


def _water_quality(db: Session, network_id: int | None) -> AttentionItem | None:
    has_results = db.execute(
        text("""
        SELECT EXISTS (
            SELECT 1 FROM resultados_calidad WHERE (CAST(:network AS integer) IS NULL OR red_id = :network)
        )
    """),
        {"network": network_id},
    ).scalar_one()
    if has_results:
        return None
    return AttentionItem(module="calidad", level="no_data", message="Sin datos de cloro residual")


def _signature(db: Session, _network_id: int | None) -> AttentionItem | None:
    """Documents belong to the organization, not to one network."""
    pending = db.execute(text("SELECT COUNT(*) FROM documentos_firmados WHERE estado = 'pendiente_firma'")).scalar_one()
    if not pending:
        return None
    return AttentionItem(
        module="firma",
        level="notice",
        count=pending,
        message=_count_text(pending, "documento por firmar", "documentos por firmar"),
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
