# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Assistant (E3a): personal sessions, questions answered in the background and approvals. Off by default.

POST   /assistant/sessions                      new session
GET    /assistant/sessions                      own sessions
GET    /assistant/sessions/{id}                 a session with its questions
DELETE /assistant/sessions/{id}                 deletes it with its text
POST   /assistant/sessions/{id}/questions       asks; 202, and the answer is read by polling
GET    /assistant/questions/{id}                status of a question
POST   /assistant/approvals/{id}/decision       approves or rejects, with the password
GET    /assistant/retention                     days the organization keeps the sessions
PUT    /assistant/retention                     changes them (admin)

The four roles have it, each one only with what they can already see and launch (ADR 0021). Row-level security leaves each
person with their own sessions: one of somebody else answers 404.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from api.core import access_log
from api.core.security import require_role
from api.deps import get_db
from api.schemas.assistant import (
    DecisionIn,
    DecisionOut,
    QuestionIn,
    QuestionOut,
    RetentionIn,
    RetentionOut,
    SessionDetailOut,
    SessionsOut,
)
from api.services.assistant import approvals, sessions

router = APIRouter(prefix="/assistant", tags=["Asistente"])

EVERYONE = ["admin", "gerencia", "ingeniero", "operador"]


def _no_store(response: Response) -> None:
    """These answers have the person's text: no cache keeps them."""
    response.headers["Cache-Control"] = "no-store"


@router.post("/sessions", status_code=status.HTTP_201_CREATED, response_model=SessionDetailOut, summary="Crear sesión")
def create_session(
    response: Response, db: Session = Depends(get_db), current_user: dict = Depends(require_role(EVERYONE))
) -> dict[str, Any]:
    """Abre una sesión personal. Se borra sola en la fecha ``expires_at``; su dueño puede borrarla antes."""
    sessions.require_available()
    _no_store(response)
    return sessions.create_session(db, current_user["organization_id"], current_user["id"])


@router.get("/sessions", response_model=SessionsOut, summary="Listar mis sesiones")
def list_sessions(
    response: Response, db: Session = Depends(get_db), current_user: dict = Depends(require_role(EVERYONE))
) -> dict[str, Any]:
    """Sesiones de la persona, de la más reciente a la más antigua."""
    sessions.require_available()
    _no_store(response)
    return {"sessions": sessions.list_sessions(db)}


@router.get("/sessions/{session_id}", response_model=SessionDetailOut, summary="Ver una sesión")
def get_session(
    session_id: uuid.UUID,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EVERYONE)),
) -> dict[str, Any]:
    """Una sesión propia con sus preguntas y respuestas."""
    sessions.require_available()
    _no_store(response)
    return sessions.session_detail(db, session_id)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Borrar mi sesión")
def delete_session(
    session_id: uuid.UUID, db: Session = Depends(get_db), current_user: dict = Depends(require_role(EVERYONE))
) -> None:
    """Borra de una vez la sesión y su texto. En los respaldos puede quedar hasta 30 días más."""
    sessions.require_available()
    sessions.delete_session(db, session_id)


@router.post(
    "/sessions/{session_id}/questions",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=QuestionOut,
    summary="Hacer una pregunta",
)
def ask(
    session_id: uuid.UUID,
    body: QuestionIn,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EVERYONE)),
) -> dict[str, Any]:
    """Deja la pregunta en la cola y responde de inmediato. El resultado se consulta en ``/assistant/questions/{id}``."""
    sessions.require_available()
    _no_store(response)
    return sessions.ask(db, current_user["organization_id"], current_user["id"], session_id, body.question)


@router.get("/questions/{question_id}", response_model=QuestionOut, summary="Consultar una pregunta")
def get_question(
    question_id: uuid.UUID,
    response: Response,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EVERYONE)),
) -> dict[str, Any]:
    """Estado de la pregunta y, si todas las cifras tienen respaldo, la respuesta."""
    sessions.require_available()
    _no_store(response)
    return sessions.question_detail(db, question_id)


@router.post("/approvals/{approval_id}/decision", response_model=DecisionOut, summary="Decidir una aprobación")
def decide(
    approval_id: uuid.UUID,
    body: DecisionIn,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(EVERYONE)),
) -> dict[str, Any]:
    """Aprueba o rechaza, con la contraseña. Se decide una sola vez y vence a las 24 horas."""
    sessions.require_available()
    return approvals.decide(
        db,
        organization_id=current_user["organization_id"],
        user_id=current_user["id"],
        approval_id=approval_id,
        approve=body.decision == "aprobar",
        password=body.password,
        resume=sessions.send,
    )


@router.get("/retention", response_model=RetentionOut, summary="Plazo de conservación")
def get_retention(
    db: Session = Depends(get_db), current_user: dict = Depends(require_role(EVERYONE))
) -> dict[str, Any]:
    """Días que la organización conserva las sesiones del asistente."""
    sessions.require_available()
    return sessions.retention(db)


@router.put("/retention", response_model=RetentionOut, summary="Cambiar el plazo de conservación")
def set_retention(
    body: RetentionIn,
    request: Request,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin"])),
) -> dict[str, Any]:
    """Entre 30 y 365 días. Al bajarlo, las sesiones más viejas se borran en la siguiente limpieza."""
    sessions.require_available()
    result = sessions.set_retention(db, current_user["organization_id"], body.retention_days)
    access_log.register(
        access_log.ASSISTANT_RETENTION_CHANGED,
        request=request,
        user=current_user,
        detail={"days": body.retention_days},
    )
    return result
