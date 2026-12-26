# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Flows of the visit plans that combine several steps (F10a).

They used to live in the visits router: enqueueing the plan's simulation (recording the error
if the queue does not answer) and the plan's printable sheet, which reuses the current link
(F10a step 0) and only creates one if the plan has none. The rules of each step stay in
``visits.py``.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request

from api.core import access_log
from api.services import visits as svc

logger = logging.getLogger(__name__)


def enqueue_simulation(db: Session, plan_id: int, network_id: int) -> str | None:
    """Enqueues the plan's simulation; if the queue does not answer, leaves it as ``error`` and returns None."""
    from core.tracked_task import enqueue

    def bind_context(tid: str) -> None:
        db.execute(
            text("UPDATE visit_plans SET simulation_task_id = :t, simulation_status = 'pendiente' WHERE id = :p"),
            {"t": tid, "p": plan_id},
        )

    try:
        return enqueue(
            db,
            "api.tasks.visit_tasks.simulate_visit_plan",
            kind="plan_visita",
            reference_id=plan_id,
            network_id=network_id,
            args=[plan_id],
            before_send=bind_context,
        )
    except Exception as exc:
        logger.error("No se pudo encolar la simulación del plan %s: %s", plan_id, exc, exc_info=True)
        db.rollback()
        db.execute(
            text("UPDATE visit_plans SET simulation_status = 'error', simulation_error = :e WHERE id = :p"),
            {"e": "la cola de simulación no está disponible", "p": plan_id},
        )
        db.commit()
        return None


def resimulate(db: Session, plan_id: int) -> str | None:
    """Enqueues again the simulation of the plan with its network."""
    return enqueue_simulation(db, plan_id, svc._plan(db, plan_id)["network_id"])


def pdf_sheet(
    db: Session, request: Request, plan_id: int, token: str | None, day_count: int, user: dict[str, Any]
) -> tuple[bytes, dict[str, Any], bool]:
    """Printable sheet of the plan with the QR to the link; returns (pdf, link, whether the link is new).

    Printing does NOT create links if the plan already has a reprintable one: it is reused
    (``enlace_visita_reimpreso``). A new one only if none is current.
    """
    from api.services.visit_pdf import generate_plan_pdf

    p = svc._open_plan(db, plan_id)
    current = svc.link_from_token(db, plan_id, token) if token else None
    if token and not current:
        raise svc.PlanError("El enlace indicado no está vigente para este plan", 422)
    new_item = False
    link: dict[str, Any] | None
    if current and token:
        link = {"id": current["id"], "url": svc.link_url(token), "expires_at": current["expires_at"].isoformat()}
    else:
        link = svc.reprintable_link(db, plan_id)
        if link is None and svc.current_links(db, plan_id):
            raise svc.PlanError(
                "El plan tiene un enlace vigente creado antes de que la hoja se pudiera reimprimir con el "
                "mismo enlace. Use «Generar enlace nuevo» (revoca el anterior) y vuelva a imprimir.",
                409,
            )
        if link is None:
            link = svc.create_link(db, plan_id, day_count, user["id"])
            new_item = True
            db.commit()
            access_log.register(
                access_log.VISIT_LINK_CREATED,
                request=request,
                user=user,
                detail={"plan_id": plan_id, "enlace_id": link["id"], "vence_en": link["expires_at"], "para": "pdf"},
            )
    if not new_item:
        access_log.register(
            access_log.VISIT_LINK_REPRINTED,
            request=request,
            user=user,
            detail={"plan_id": plan_id, "enlace_id": link["id"], "para": "pdf"},
        )
    data = svc.plan_detail(db, plan_id)
    content = generate_plan_pdf(data, svc.network_geometry(db, p["network_id"]), link, user.get("username") or "")
    return content, link, new_item
