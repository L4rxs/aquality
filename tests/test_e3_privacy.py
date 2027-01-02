# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: the text only lives where it can be deleted. The whole database, Valkey and the logs are searched (ADR 0021)."""

from __future__ import annotations

import time
import uuid

import pytest

from api.core import rls
from api.core.database import system_session
from api.services import agent_ledger
from api.services.assistant import sessions
from core.celery_app import celery_app
from tests import assistant_env as env
from tests.owner_db import owner_sql

TABLES = {"assistant_messages", "assistant_approvals"}


@pytest.fixture(scope="module")
def org(stack: env.Stack):
    with env.organization() as found:
        yield found


@pytest.fixture(scope="module")
def person(stack: env.Stack, org: env.Organization) -> env.Person:
    return env.Person(stack, org.names["ingeniero"])


def _nowhere(stack: env.Stack, *needles: str, allowed: set[str] = frozenset()) -> None:
    for needle in needles:
        assert set(env.find_in_database(needle)) <= allowed, needle
        assert needle.encode() not in stack.everything_in_valkey(), needle
        assert needle not in stack.everything_logged(), needle


def test_the_text_is_only_in_the_tables_of_the_assistant(stack: env.Stack, org, person) -> None:
    """Answered, blocked and waiting for an approval; and, when the sessions are deleted, nowhere."""
    mark = f"zafiro{uuid.uuid4().hex[:12]}"
    asked = [
        person.ask(f"{mark} [cierre red={org.networks[0]} tubo={env.PIPE}]"),
        person.ask(f"{mark} [inventa]"),
        person.ask(f"{mark} [aprobar red={org.networks[0]}]"),
    ]
    final = [person.wait(question["id"]) for question in asked]
    assert [f["status"] for f in final] == ["respondida", "bloqueada", "espera_aprobacion"]
    answer = final[0]["answer"]
    assert set(env.find_in_database(mark)) == {"assistant_messages"}  # the search does find it
    _nowhere(stack, mark, answer, "nota secreta de prueba", "La presión mínima es de 23,7 mca", allowed=TABLES)
    assert "23,7" not in env.json_text(env.stored(asked[1]["id"]))  # what was blocked is not stored at all
    for question in asked:
        assert person.http.delete(f"/assistant/sessions/{question['session_id']}").status_code == 204
    _nowhere(stack, mark, answer, "nota secreta de prueba")
    # The evidence stays: who, when and with which tools, without the text
    assert all(env.ledger(question["id"]) for question in asked)


def test_a_malformed_answer_leaves_no_text(stack: env.Stack, person) -> None:
    """E3a2: the model answers with free text, twice. Nothing of it is stored, sent or logged."""
    mark = f"rubi{uuid.uuid4().hex[:12]}"
    final = person.wait(person.ask(f"{mark} [malformada]")["id"])
    assert (final["status"], final["reason"], final["answer"]) == ("fallida", "respuesta_no_valida", None)
    _nowhere(stack, mark, allowed={"assistant_messages"})
    _nowhere(stack, "La presión mínima es de 23,7 mca")


def test_deleting_while_it_runs_does_not_bring_the_text_back(stack: env.Stack, person) -> None:
    mark = f"topacio{uuid.uuid4().hex[:12]}"
    question = person.ask(f"{mark} [lento segundos=2]")
    person.wait(question["id"], until=("en_curso",))
    assert person.http.delete(f"/assistant/sessions/{question['session_id']}").status_code == 204
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        ended = owner_sql(
            "SELECT result->>'question_status' FROM async_tasks WHERE task_name = :n AND status = 'COMPLETED' "
            "ORDER BY updated_at DESC LIMIT 1",
            n=sessions.ANSWER_TASK,
        )
        if ended and ended[0][0] in ("descartada", "fallida") and len(env.ledger(question["id"])) > 1:
            break
        time.sleep(0.3)
    assert not owner_sql("SELECT 1 FROM assistant_messages WHERE id = :i", i=question["id"])
    assert "respuesta" not in [e["event_type"] for e in env.ledger(question["id"])]
    _nowhere(stack, mark)


def test_the_same_task_twice_answers_once(stack: env.Stack, org, person) -> None:
    question = person.ask(f"[cierre red={org.networks[0]} tubo={env.PIPE}]")
    first = person.wait(question["id"])
    task = env.stored(question["id"])["task_id"]
    context = rls.for_organization(org.id, user_id=org.users["ingeniero"])
    with rls.context(context), celery_app.connection_for_write(env._valkey_url()) as connection:
        for _ in range(2):
            celery_app.send_task(
                sessions.ANSWER_TASK, args=[question["id"]], task_id=task, queue="agents", connection=connection
            )
    person.wait(person.ask("[otra]")["id"])  # the queue is in order: when this ends, the copies have gone through
    assert person.http.get(f"/assistant/questions/{question['id']}").json() == first
    events = [e["event_type"] for e in env.ledger(question["id"])]
    assert events.count("pregunta") == events.count("respuesta") == 1


def test_sessions_expire_with_the_days_of_their_organization(org) -> None:
    def session(age_days: int) -> str:
        run = env.start_run(org.id, org.users["operador"], "vieja")
        return str(
            owner_sql(
                """UPDATE assistant_sessions SET created_at = now() - make_interval(days => :d)
                    WHERE id = (SELECT session_id FROM assistant_messages WHERE id = :i) RETURNING id""",
                d=age_days,
                i=run.message_id,
            )[0][0]
        )

    def purge() -> None:
        from api.tasks.maintenance_tasks import purge_assistant

        with rls.context(rls.SYSTEM):
            purge_assistant.run()

    def alive(*ids: str) -> list[bool]:
        return [bool(owner_sql("SELECT 1 FROM assistant_sessions WHERE id = CAST(:i AS uuid)", i=i)) for i in ids]

    ids = session(89), session(91)
    purge()
    assert alive(*ids) == [True, False]
    assert not owner_sql("SELECT 1 FROM assistant_messages WHERE session_id = CAST(:i AS uuid)", i=ids[1])
    owner_sql("INSERT INTO assistant_settings (organization_id, retention_days) VALUES (:o, 30)", o=org.id)
    recent = session(29)
    purge()
    assert alive(ids[0], recent) == [False, True]


def test_the_cleanup_does_not_depend_on_the_assistant_worker() -> None:
    from core.celery_app import QUEUE_AGENTS

    (entry,) = [e for e in celery_app.conf.beat_schedule.values() if e["task"].endswith("purge_assistant")]
    queue = celery_app.amqp.router.route({}, entry["task"])["queue"].name
    assert queue == "default" != QUEUE_AGENTS
    assert celery_app.amqp.router.route({}, sessions.ANSWER_TASK)["queue"].name == QUEUE_AGENTS


def test_the_fingerprint_of_the_question_needs_the_key_of_the_session(org) -> None:
    """Whoever reads the ledger cannot check whether a phrase was asked: the key is not there, and it is deleted."""
    run = env.start_run(org.id, org.users["operador"], "¿Cuál es la clave?")
    sessions.record_question(run)
    stored = env.ledger(run.message_id)[0]["question_sha256"]
    assert stored == agent_ledger.question_fingerprint(run.key, run.message_id, run.question)
    for guess in (
        agent_ledger.sha256_text(run.question),
        agent_ledger.sha256_text(f"{run.message_id}:{run.question}"),
        agent_ledger.sha256_text(f"{run.message_id}{run.question}"),
        agent_ledger.question_fingerprint(bytes(32), run.message_id, run.question),
    ):
        assert guess != stored
    assert not env.find_in_database(run.key.hex()).keys() - {"assistant_sessions"}


def test_the_chain_still_verifies_with_old_and_new_rows(org) -> None:
    """Rows as E2 wrote them, with no person nor key, and the ones of the assistant, in the same chain."""
    execution = str(uuid.uuid4())
    agent_ledger.record_event(
        organization_id=org.id,
        execution_id=execution,
        event_type=agent_ledger.EVENT_QUESTION,
        user_id=org.users["admin"],
        question_sha256=agent_ledger.sha256_text(f"{execution}:¿pregunta de antes?"),
    )
    run = env.start_run(org.id, org.users["operador"], "¿pregunta de ahora?")
    sessions.record_question(run)
    sessions.answer(run, "Sin datos.", figures=[], sources=[], tools=set(), networks=set())
    with system_session() as db:
        report = agent_ledger.verify(db, organization_id=org.id).as_dict()
    assert report["ok"] is True, report
