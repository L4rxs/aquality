# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Flujos de los planes de visita que combinan varios pasos (F10a).

Antes vivían en ``api/routers/visitas.py``: el encolado de la simulación del
plan (con su registro de error si la cola no responde) y la hoja imprimible
del plan, que reutiliza el enlace vigente (paso 0 de F10a) y solo crea uno si
el plan no tiene ninguno. Las reglas de cada paso siguen en ``visitas.py``.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.requests import Request

from api.core import bitacora
from api.services import visitas as svc

logger = logging.getLogger(__name__)


def encolar_simulacion(db: Session, plan_id: int, red_id: int) -> str | None:
    """Encola la simulación del plan; si la cola no responde, lo deja en ``error`` y devuelve None."""
    from core.tareas import encolar

    def vincular(tid: str) -> None:
        db.execute(
            text("UPDATE planes_visita SET simulacion_task_id = :t, simulacion_estado = 'pendiente' WHERE id = :p"),
            {"t": tid, "p": plan_id},
        )

    try:
        return encolar(
            db,
            "api.tasks.visitas_tasks.simular_plan_visita",
            tipo="plan_visita",
            referencia_id=plan_id,
            municipio_id=red_id,
            args=[plan_id],
            antes_de_enviar=vincular,
        )
    except Exception as exc:
        logger.error("No se pudo encolar la simulación del plan %s: %s", plan_id, exc, exc_info=True)
        db.rollback()
        db.execute(
            text("UPDATE planes_visita SET simulacion_estado = 'error', simulacion_error = :e WHERE id = :p"),
            {"e": "la cola de simulación no está disponible", "p": plan_id},
        )
        db.commit()
        return None


def resimular(db: Session, plan_id: int) -> str | None:
    """Encola de nuevo la simulación del plan con su red."""
    return encolar_simulacion(db, plan_id, svc._plan(db, plan_id)["red_id"])


def hoja_pdf(
    db: Session, request: Request, plan_id: int, token: str | None, dias: int, usuario: dict[str, Any]
) -> tuple[bytes, dict[str, Any], bool]:
    """Hoja imprimible del plan con el QR al enlace; devuelve (pdf, enlace, si el enlace es nuevo).

    Imprimir NO crea enlaces si el plan ya tiene uno reimprimible: se reutiliza
    (``enlace_visita_reimpreso``). Uno nuevo solo si no hay ninguno vigente.
    """
    from api.services.visitas_pdf import generar_pdf_plan

    p = svc._plan_abierto(db, plan_id)
    vigente = svc.enlace_de_token(db, plan_id, token) if token else None
    if token and not vigente:
        raise svc.PlanError("El enlace indicado no está vigente para este plan", 422)
    nuevo = False
    enlace: dict[str, Any] | None
    if vigente and token:
        enlace = {"id": vigente["id"], "url": svc.url_enlace(token), "vence_en": vigente["vence_en"].isoformat()}
    else:
        enlace = svc.enlace_reimprimible(db, plan_id)
        if enlace is None and svc.enlaces_vigentes(db, plan_id):
            raise svc.PlanError(
                "El plan tiene un enlace vigente creado antes de que la hoja se pudiera reimprimir con el "
                "mismo enlace. Use «Generar enlace nuevo» (revoca el anterior) y vuelva a imprimir.",
                409,
            )
        if enlace is None:
            enlace = svc.crear_enlace(db, plan_id, dias, usuario["id"])
            nuevo = True
            db.commit()
            bitacora.registrar(
                bitacora.ENLACE_VISITA_CREADO,
                request=request,
                usuario=usuario,
                detalle={"plan_id": plan_id, "enlace_id": enlace["id"], "vence_en": enlace["vence_en"], "para": "pdf"},
            )
    if not nuevo:
        bitacora.registrar(
            bitacora.ENLACE_VISITA_REIMPRESO,
            request=request,
            usuario=usuario,
            detalle={"plan_id": plan_id, "enlace_id": enlace["id"], "para": "pdf"},
        )
    datos = svc.detalle_plan(db, plan_id)
    contenido = generar_pdf_plan(datos, svc.geometria_red(db, p["red_id"]), enlace, usuario.get("username") or "")
    return contenido, enlace, nuevo
