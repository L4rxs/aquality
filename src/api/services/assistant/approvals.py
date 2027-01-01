# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Deferred approvals of the assistant (E3a, ADR 0021): a call waits until the person decides with their password.

- What is approved is what was stored: the tool, its arguments and the state of the hydraulic model and the rules
  (``context_sha256``). If any of them changes, the approval expires.
- A decision is taken once (``SELECT … FOR UPDATE`` and the guard of the database) and is used once (``use``).
- The evidence that lasts is the event of ``agent_ledger``, with fingerprints only. It is written **before** the
  decision is stored: without evidence there is no decision.

No tool asks for approval until E5: today only the tests use it.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Mapping
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.core.errors import DomainError
from api.core.tool_session import organization_session
from api.services import agent_ledger, signature
from api.services.tools.base import ToolError
from api.services.tools.provenance import current_rules_version, network_provenance_info

APPROVED, REJECTED, EXPIRED, WAITING = "aprobada", "rechazada", "vencida", "pendiente"


def context_fingerprint(db: Session, arguments: Mapping[str, Any]) -> str | None:
    """Fingerprint of the hydraulic model of the network and of the rules. None if the person cannot see the network."""
    model: str | None = None
    network_id = arguments.get("network_id")
    if isinstance(network_id, int):
        try:
            info = network_provenance_info(db, network_id, require_model=True)
        except ToolError:
            return None
        model = f"{info['model_version_id']}:{info['model_sha256']}"
    return agent_ledger.sha256_canonical({"modelo": model, "reglas": current_rules_version(db)})


def request_approval(
    db: Session,
    *,
    organization_id: int,
    user_id: int,
    message_id: str,
    tool_call_id: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> bool:
    """Stores a call that waits for the person. False if the network is not visible to them."""
    context = context_fingerprint(db, arguments)
    if context is None:
        return False
    db.execute(
        text("""
            INSERT INTO assistant_approvals (message_id, organization_id, user_id, tool_call_id, tool_name, arguments,
                                             input_sha256, context_sha256)
            VALUES (CAST(:m AS uuid), :o, :u, :call, :tool, CAST(:args AS jsonb), :input, :context)
        """),
        {
            "m": message_id,
            "o": organization_id,
            "u": user_id,
            "call": tool_call_id,
            "tool": tool_name,
            "args": json.dumps(arguments, ensure_ascii=False),
            "input": agent_ledger.sha256_canonical(arguments),
            "context": context,
        },
    )
    return True


def decide(
    db: Session,
    *,
    organization_id: int,
    user_id: int,
    approval_id: uuid.UUID,
    approve: bool,
    password: str,
    resume: Callable[[Session, str], None],
) -> dict[str, Any]:
    """Takes the decision of the person. ``resume`` sends the question back to the queue when nothing else is waiting.

    404 if it is not theirs, 403 or 429 for the password, 409 if it was already decided and 410 if it expired.
    """
    row = (
        db.execute(
            text("""
                SELECT a.id, a.message_id, a.tool_name, a.arguments, a.input_sha256, a.context_sha256, a.status,
                       a.expires_at, a.expires_at <= now() AS is_late, m.status AS message_status
                  FROM assistant_approvals a
                  JOIN assistant_messages m ON m.id = a.message_id
                 WHERE a.id = CAST(:i AS uuid)
                   FOR UPDATE
            """),
            {"i": str(approval_id)},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "La aprobación no existe")
    if row["status"] == EXPIRED:
        raise DomainError(410, "La aprobación venció y no se ejecutó nada. Haga la pregunta de nuevo.")
    if row["status"] != WAITING or row["message_status"] != "espera_aprobacion":
        raise DomainError(409, "Esta aprobación ya se decidió y no se puede cambiar")
    signature.reauthenticate(db, user_id, password, action="la decisión")
    if row["is_late"] or context_fingerprint(db, row["arguments"]) != row["context_sha256"]:
        expire(db, str(row["message_id"]))
        db.commit()
        raise DomainError(
            410,
            "La aprobación venció: pasaron 24 horas o cambiaron el modelo hidráulico o las reglas. No se ejecutó nada.",
        )
    agent_ledger.record_event(
        organization_id=organization_id,
        execution_id=row["message_id"],
        event_type=agent_ledger.EVENT_APPROVAL if approve else agent_ledger.EVENT_REJECTION,
        user_id=user_id,
        tool_name=row["tool_name"],
        input_sha256=row["input_sha256"],
        approval={"reautenticado": True, "approval_id": str(row["id"]), "context_sha256": row["context_sha256"]},
    )
    status = APPROVED if approve else REJECTED
    db.execute(
        text("UPDATE assistant_approvals SET status = :s, decided_at = now() WHERE id = :i"),
        {"s": status, "i": row["id"]},
    )
    waiting = db.execute(
        text("SELECT count(*) FROM assistant_approvals WHERE message_id = :m AND status = 'pendiente'"),
        {"m": row["message_id"]},
    ).scalar_one()
    if waiting:
        db.commit()
    else:
        resume(db, str(row["message_id"]))
    return {"id": row["id"], "question_id": row["message_id"], "status": status}


def expire(db: Session, message_id: str | None = None) -> int:
    """Expires the late approvals, or the ones of ``message_id`` whatever their date, and ends their questions."""
    db.execute(
        text("""
            UPDATE assistant_approvals SET status = 'vencida', decided_at = now()
             WHERE status = 'pendiente'
               AND (message_id = CAST(:m AS uuid) OR (CAST(:m AS uuid) IS NULL AND expires_at <= now()))
        """),
        {"m": message_id},
    )
    ended = db.execute(
        text("""
            UPDATE assistant_messages m
               SET status = 'fallida', reason = 'aprobacion_vencida', completed_at = now(), resume_state = NULL
             WHERE m.status = 'espera_aprobacion'
               AND EXISTS (SELECT 1 FROM assistant_approvals a WHERE a.message_id = m.id AND a.status = 'vencida')
         RETURNING m.id
        """)
    ).all()
    return len(ended)


def use(
    organization_id: int,
    user_id: int,
    execution_id: str,
    *,
    tool_name: str,
    arguments: Mapping[str, Any],
    input_model: type[BaseModel],
) -> bool:
    """Spends the approval of exactly this call. False if there is none, it expired, it was used or its context changed.

    The ``/mcp/`` server asks for it: a worker that skipped the approval would not be able to run the tool either.
    Both sides are compared with ``input_model``, because the server fills in the optional arguments that the model
    left out.
    """

    def complete(values: Mapping[str, Any]) -> dict[str, Any] | None:
        try:
            return input_model.model_validate(dict(values)).model_dump(mode="json")
        except ValidationError:
            return None

    asked = complete(arguments)
    if asked is None:
        return False
    with organization_session(organization_id, user_id=user_id) as db:
        approved = db.execute(
            text("""
                SELECT id, arguments FROM assistant_approvals
                 WHERE message_id = CAST(:m AS uuid) AND tool_name = :tool AND context_sha256 = :context
                   AND status = 'aprobada' AND used_at IS NULL AND expires_at > now()
                 ORDER BY created_at
                   FOR UPDATE
            """),
            {"m": execution_id, "tool": tool_name, "context": context_fingerprint(db, asked)},
        ).all()
        chosen = next((row.id for row in approved if complete(row.arguments) == asked), None)
        if chosen is None:
            return False
        db.execute(text("UPDATE assistant_approvals SET used_at = now() WHERE id = :i"), {"i": chosen})
        return True
