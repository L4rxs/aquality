# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Personal sessions of the assistant and their questions (E3a, ADR 0021).

The text of a question or an answer only lives in ``assistant_messages`` (and in ``assistant_approvals`` and
``resume_state`` while it waits). It never goes into a Celery parameter or result, ``async_tasks``, a log or an error
message: `private_text` hides the database errors, which would carry the parameters of the statement.

Row-level security leaves each person with their own rows; the queries do not repeat that filter.
"""

from __future__ import annotations

import json
import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.core import sessions as valkey
from api.core.errors import DomainError
from api.core.security import current_role
from api.core.tool_session import organization_session
from api.services import agent_ledger
from api.services.assistant import approvals, provider
from api.services.tools.access import roles_of
from core.config import settings
from core.tracked_task import enqueue

ANSWER_TASK = "api.tasks.agent_tasks.answer_question"
TASK_KIND = "asistente"
DEFAULT_RETENTION_DAYS = 90
MAX_SESSIONS_LISTED = 100

ANSWERED, BLOCKED, FAILED = "respondida", "bloqueada", "fallida"

# Code stored with a question that has no answer → what the person reads
REASONS: dict[str, str] = dict(
    (
        (
            "cifra_sin_respaldo",
            "La respuesta se bloqueó: tenía algún dato que no salió de las herramientas de Aquality.",
        ),
        (
            "modelo_no_disponible",
            "El asistente no está disponible: no hay un modelo de lenguaje configurado o no responde.",
        ),
        ("herramientas_no_disponibles", "El servicio de herramientas no respondió. Intente de nuevo en unos minutos."),
        ("limite_alcanzado", "La pregunta necesitó demasiados pasos y se detuvo. Hágala más concreta."),
        ("plazo_vencido", "La respuesta tardó demasiado y se detuvo. Intente de nuevo."),
        ("respuesta_no_valida", "El modelo no dio una respuesta que se pueda usar. Intente de nuevo."),
        ("acceso_retirado", "Su acceso cambió mientras se respondía: no se entrega la respuesta."),
        ("aprobacion_vencida", "La aprobación venció y no se ejecutó nada. Haga la pregunta de nuevo."),
        ("interrumpida", "El servicio se interrumpió mientras respondía. Haga la pregunta de nuevo."),
        ("error_interno", "No se pudo responder por un error interno. Intente de nuevo."),
    )
)

_LUA_COUNT = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {n, redis.call('TTL', KEYS[1])}
"""


class StorageError(RuntimeError):
    """The database failed in a statement with private text; only the kind of error is kept."""


@contextmanager
def private_text() -> Iterator[None]:
    try:
        yield
    except SQLAlchemyError as exc:
        raise StorageError(type(exc).__name__) from None


def require_available() -> None:
    """503 if the assistant is turned off or has no model."""
    if not settings.assistant_enabled:
        raise DomainError(503, "El asistente está apagado en esta instalación.")


# ─── Sessions ───────────────────────────────────────────────────────────────

_SESSIONS = """
    SELECT s.id, s.created_at,
           s.created_at + make_interval(days => COALESCE(
               (SELECT c.retention_days FROM assistant_settings c WHERE c.organization_id = s.organization_id), :days
           )) AS expires_at
      FROM assistant_sessions s
"""


def create_session(db: Session, organization_id: int, user_id: int) -> dict[str, Any]:
    with private_text():
        session_id = db.execute(
            text("""
                INSERT INTO assistant_sessions (organization_id, user_id, fingerprint_key)
                VALUES (:o, :u, :k) RETURNING id
            """),
            {"o": organization_id, "u": user_id, "k": secrets.token_bytes(32)},
        ).scalar_one()
        db.commit()
    return session_detail(db, session_id)


def list_sessions(db: Session) -> list[dict[str, Any]]:
    """Sessions of the person, the most recent first, with the start of their first question."""
    rows = db.execute(
        text(f"""
            SELECT s.*, q.total AS question_count, q.title
              FROM ({_SESSIONS}) s
              CROSS JOIN LATERAL (
                  SELECT count(*) AS total, left((array_agg(m.question ORDER BY m.created_at))[1], 120) AS title
                    FROM assistant_messages m WHERE m.session_id = s.id
              ) q
             ORDER BY s.created_at DESC
             LIMIT :limit
        """),
        {"days": DEFAULT_RETENTION_DAYS, "limit": MAX_SESSIONS_LISTED},
    ).mappings()
    return [dict(row) for row in rows]


def session_detail(db: Session, session_id: uuid.UUID) -> dict[str, Any]:
    row = (
        db.execute(text(f"{_SESSIONS} WHERE s.id = :i"), {"days": DEFAULT_RETENTION_DAYS, "i": session_id})
        .mappings()
        .first()
    )
    if row is None:
        raise DomainError(404, "La sesión no existe")
    return {**row, "questions": _questions(db, "m.session_id = :i", session_id)}


def delete_session(db: Session, session_id: uuid.UUID) -> None:
    """Deletes the session with its key, questions, answers and approvals. A running question is not stored later."""
    deleted = db.execute(text("DELETE FROM assistant_sessions WHERE id = :i"), {"i": session_id})
    db.commit()
    if not getattr(deleted, "rowcount", 0):
        raise DomainError(404, "La sesión no existe")


# ─── Questions ──────────────────────────────────────────────────────────────


def _questions(db: Session, where: str, value: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        db.execute(
            text(f"""
                SELECT m.id, m.session_id, m.status, m.reason, m.question, m.answer, m.verified_figures AS facts,
                       m.sources, m.created_at, m.completed_at,
                       COALESCE((SELECT jsonb_agg(jsonb_build_object(
                                    'id', a.id, 'tool_name', a.tool_name, 'arguments', a.arguments,
                                    'status', a.status, 'expires_at', a.expires_at) ORDER BY a.created_at)
                                   FROM assistant_approvals a WHERE a.message_id = m.id), '[]'::jsonb) AS approvals
                  FROM assistant_messages m
                 WHERE {where}
                 ORDER BY m.created_at
            """),
            {"i": value},
        )
        .mappings()
        .all()
    )
    return [
        {
            **row,
            "figures": [fact for fact in row["facts"] if _is_figure(fact)],
            "message": REASONS.get(row["reason"]) if row["reason"] else None,
        }
        for row in rows
    ]


def _is_figure(fact: dict[str, Any]) -> bool:
    """A datum can also be a name, a state or «Sin datos»."""
    return isinstance(fact["value"], int | float)


def question_detail(db: Session, question_id: uuid.UUID) -> dict[str, Any]:
    """Status of a question. A late approval expires here too, without waiting for the scheduled task."""
    if approvals.expire(db):
        db.commit()
    found = _questions(db, "m.id = :i", question_id)
    if not found:
        raise DomainError(404, "La pregunta no existe")
    return found[0]


def _count_question(user_id: int) -> None:
    """429 when the person has asked too much in the last hour. The counter only has their number."""
    try:
        count, wait = valkey.redis_client().eval(  # type: ignore[no-untyped-call]
            _LUA_COUNT, 1, f"{valkey.PREFIX}:asistente:preguntas:{int(user_id)}", 3600
        )
    except redis.RedisError as exc:
        raise DomainError(503, "No se pudo comprobar el límite de preguntas. Intente más tarde.") from exc
    if int(count) > settings.assistant_questions_per_hour:
        raise DomainError(
            429,
            f"Llegó al límite de {settings.assistant_questions_per_hour} preguntas por hora. Intente más tarde.",
            headers={"Retry-After": str(max(int(wait), 1))},
        )


def ask(db: Session, organization_id: int, user_id: int, session_id: uuid.UUID, question: str) -> dict[str, Any]:
    """Stores the question and sends its identifier (never its text) to the ``agents`` queue."""
    if not provider.configured():
        raise DomainError(503, REASONS["modelo_no_disponible"])
    if not db.execute(text("SELECT 1 FROM assistant_sessions WHERE id = :i"), {"i": session_id}).scalar():
        raise DomainError(404, "La sesión no existe")
    _count_question(user_id)
    try:
        with private_text():
            message_id = db.execute(
                text("""
                    INSERT INTO assistant_messages (session_id, organization_id, user_id, question, model_profile)
                    VALUES (:s, :o, :u, :q, :p)
                    ON CONFLICT (session_id) WHERE status IN ('en_cola', 'en_curso', 'espera_aprobacion') DO NOTHING
                 RETURNING id
                """),
                {
                    "s": session_id,
                    "o": organization_id,
                    "u": user_id,
                    "q": question,
                    "p": settings.assistant_model_profile,
                },
            ).scalar()
    except StorageError:
        raise DomainError(503, "No se pudo guardar la pregunta. Intente de nuevo.") from None
    if message_id is None:
        raise DomainError(409, "Esta sesión ya tiene una pregunta en proceso. Espere la respuesta antes de hacer otra.")
    try:
        send(db, str(message_id))
    except Exception:  # noqa: BLE001 - the queue is down: the question is already marked as failed
        raise DomainError(503, "No se pudo enviar la pregunta a la cola. Intente más tarde.") from None
    return question_detail(db, message_id)


def send(db: Session, message_id: str) -> None:
    """Puts a question in the queue: a new one, or one whose approvals were decided. Commits."""

    def link(task_id: str) -> None:
        db.execute(
            text("""
                UPDATE assistant_messages SET status = 'en_cola', task_id = :t
                 WHERE id = CAST(:i AS uuid) AND status IN ('en_cola', 'espera_aprobacion')
            """),
            {"t": task_id, "i": message_id},
        )

    enqueue(db, ANSWER_TASK, kind=TASK_KIND, reference_id=0, network_id=None, args=[message_id], before_send=link)


# ─── The worker's side ──────────────────────────────────────────────────────


@dataclass(frozen=True, repr=False)
class Run:
    """A question that this worker took. ``repr`` is off so that its text never reaches a log."""

    message_id: str
    organization_id: int
    user_id: int
    question: str
    key: bytes
    resume_state: dict[str, Any] | None


def claim(organization_id: int, user_id: int, message_id: str, task_id: str, *, redelivered: bool) -> Run | None:
    """Takes a question of the queue. None if it was deleted, is already taken or has finished: it is not answered twice.

    ``redelivered``: Celery only delivers the message again when the process that had it died, so what was running is
    closed as interrupted.
    """
    parameters = {"i": message_id, "t": task_id}
    with organization_session(organization_id, user_id=user_id) as db:
        row = (
            db.execute(
                text("""
                    UPDATE assistant_messages m SET status = 'en_curso', started_at = now()
                      FROM assistant_sessions s
                     WHERE m.id = CAST(:i AS uuid) AND s.id = m.session_id AND m.task_id = :t AND m.status = 'en_cola'
                 RETURNING m.question, m.resume_state, s.fingerprint_key
                """),
                parameters,
            )
            .mappings()
            .first()
        )
        if row is None:
            if redelivered:
                db.execute(
                    text("""
                        UPDATE assistant_messages
                           SET status = 'fallida', reason = 'interrumpida', completed_at = now(), resume_state = NULL
                         WHERE id = CAST(:i AS uuid) AND task_id = :t AND status = 'en_curso'
                    """),
                    parameters,
                )
            return None
    return Run(
        message_id, organization_id, user_id, row["question"], bytes(row["fingerprint_key"]), row["resume_state"]
    )


def visible_networks(run: Run) -> list[dict[str, Any]]:
    """Networks that the person can see: for the model to know their numbers, and for the answer to name them."""
    with organization_session(run.organization_id, user_id=run.user_id) as db:
        rows = db.execute(text("SELECT id, name FROM networks WHERE is_active ORDER BY id")).mappings()
        return [dict(row) for row in rows]


def _still_allowed(db: Session, run: Run, tools: set[str], networks: set[int]) -> bool:
    role = current_role(db, run.user_id)
    visible = set(db.execute(text("SELECT unnest(aq_visible_networks())")).scalars())
    return role is not None and all(role in roles_of(tool) for tool in tools) and networks <= visible


def answer(
    run: Run,
    answer_text: str,
    *,
    figures: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    tools: set[str],
    networks: set[int],
) -> str:
    """Makes an already verified answer visible, and returns the final status. ``figures``: its data, one by one.

    The row stays locked until the end: if the person deleted the session before, nothing is stored; if they delete it
    now, the deletion waits and takes the answer with it. The event of the ledger goes first: without it, no answer.
    """
    with organization_session(run.organization_id, user_id=run.user_id) as db:
        if not db.execute(
            text("SELECT 1 FROM assistant_messages WHERE id = CAST(:i AS uuid) AND status = 'en_curso' FOR UPDATE"),
            {"i": run.message_id},
        ).scalar():
            return "descartada"
        allowed = _still_allowed(db, run, tools, networks)
        if allowed:
            agent_ledger.record_event(
                organization_id=run.organization_id,
                execution_id=run.message_id,
                event_type=agent_ledger.EVENT_RESPONSE,
                user_id=run.user_id,
                output_sha256=agent_ledger.keyed_fingerprint(run.key, run.message_id, answer_text),
                model_profile=settings.assistant_model_profile,
                detail={"verified_figures": sum(_is_figure(fact) for fact in figures)},
            )
            with private_text():
                db.execute(
                    text("""
                        UPDATE assistant_messages
                           SET status = 'respondida', answer = :a, verified_figures = CAST(:f AS jsonb),
                               sources = CAST(:s AS jsonb), completed_at = now(), resume_state = NULL
                         WHERE id = CAST(:i AS uuid)
                    """),
                    {
                        "a": answer_text,
                        "f": json.dumps(figures, ensure_ascii=False),
                        "s": json.dumps(sources, ensure_ascii=False, default=str),
                        "i": run.message_id,
                    },
                )
    return ANSWERED if allowed else close(run, FAILED, "acceso_retirado")


def close(run: Run, status: str, reason: str, *, output: str | None = None, problems: int = 0) -> str:
    """Ends a question without an answer. Only the code of the reason is stored, and a fingerprint of what was blocked."""
    with organization_session(run.organization_id, user_id=run.user_id) as db:
        db.execute(
            text("""
                UPDATE assistant_messages
                   SET status = :s, reason = :r, completed_at = now(), resume_state = NULL
                 WHERE id = CAST(:i AS uuid) AND status = 'en_curso'
            """),
            {"s": status, "r": reason, "i": run.message_id},
        )
    agent_ledger.record_event(
        organization_id=run.organization_id,
        execution_id=run.message_id,
        event_type=agent_ledger.EVENT_ERROR,
        user_id=run.user_id,
        output_sha256=agent_ledger.keyed_fingerprint(run.key, run.message_id, output) if output is not None else None,
        is_error=True,
        model_profile=settings.assistant_model_profile,
        detail={"error_code": reason, **({"unsupported_figures": problems} if problems else {})},
    )
    return status


def record_question(run: Run) -> None:
    agent_ledger.record_event(
        organization_id=run.organization_id,
        execution_id=run.message_id,
        event_type=agent_ledger.EVENT_QUESTION,
        user_id=run.user_id,
        question_sha256=agent_ledger.question_fingerprint(run.key, run.message_id, run.question),
        model_profile=settings.assistant_model_profile,
    )


def pause(run: Run, state: dict[str, Any], calls: list[tuple[str, str, dict[str, Any]]]) -> str:
    """Leaves the question waiting for the decision of the person, with what is needed to go on."""
    with organization_session(run.organization_id, user_id=run.user_id) as db, private_text():
        paused = db.execute(
            text("""
                UPDATE assistant_messages SET status = 'espera_aprobacion', resume_state = CAST(:e AS jsonb)
                 WHERE id = CAST(:i AS uuid) AND status = 'en_curso' RETURNING id
            """),
            {"e": json.dumps(state, ensure_ascii=False, default=str), "i": run.message_id},
        ).first()
        if paused is None:
            return "descartada"
        visible = all(
            [
                approvals.request_approval(
                    db,
                    organization_id=run.organization_id,
                    user_id=run.user_id,
                    message_id=run.message_id,
                    tool_call_id=call_id,
                    tool_name=tool,
                    arguments=arguments,
                )
                for call_id, tool, arguments in calls
            ]
        )
        if not visible:
            db.rollback()
    return "espera_aprobacion" if visible else close(run, FAILED, "acceso_retirado")


def decisions(run: Run) -> dict[str, bool]:
    """Decisions already taken in this question: call → approved."""
    with organization_session(run.organization_id, user_id=run.user_id) as db:
        rows = db.execute(
            text("""
                SELECT tool_call_id, status = 'aprobada' FROM assistant_approvals
                 WHERE message_id = CAST(:i AS uuid) AND status IN ('aprobada', 'rechazada') AND used_at IS NULL
            """),
            {"i": run.message_id},
        ).all()
    return {str(call): bool(approved) for call, approved in rows}


# ─── Retention ──────────────────────────────────────────────────────────────


def retention(db: Session) -> dict[str, Any]:
    days = db.execute(text("SELECT retention_days FROM assistant_settings")).scalar()
    return {"retention_days": days or DEFAULT_RETENTION_DAYS}


def set_retention(db: Session, organization_id: int, days: int) -> dict[str, Any]:
    db.execute(
        text("""
            INSERT INTO assistant_settings (organization_id, retention_days) VALUES (:o, :d)
            ON CONFLICT (organization_id) DO UPDATE SET retention_days = EXCLUDED.retention_days, updated_at = now()
        """),
        {"o": organization_id, "d": days},
    )
    db.commit()
    return retention(db)


def purge(db: Session) -> dict[str, int]:
    """Deletes the sessions older than the retention of their organization and expires the late approvals.

    The days count from the creation of the session, not from its last question: no text lasts longer than the promise.
    It runs in system mode, for every organization.
    """
    deleted = db.execute(
        text("""
            DELETE FROM assistant_sessions s
             WHERE s.created_at <= now() - make_interval(days => COALESCE(
                 (SELECT c.retention_days FROM assistant_settings c WHERE c.organization_id = s.organization_id), :days))
        """),
        {"days": DEFAULT_RETENTION_DAYS},
    )
    return {"sessions": int(getattr(deleted, "rowcount", 0)), "expired_approvals": approvals.expire(db)}
