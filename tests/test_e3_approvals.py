# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: deferred approvals with a tool of the tests: one decision, one use, 24 hours (ADR 0021)."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.exc import IntegrityError

from api.core import rls
from api.services.assistant import approvals
from api.services.model_versions import ModelStore
from tests import assistant_env as env
from tests import assistant_tool
from tests.owner_db import owner_session, owner_sql, without_triggers


@pytest.fixture(scope="module")
def org(stack: env.Stack):
    with env.organization(networks=2) as found:
        yield found
    stack.valkey.delete(f"{assistant_tool.COUNTER}:{found.id}")


@pytest.fixture(scope="module")
def person(stack: env.Stack, org: env.Organization) -> env.Person:
    return env.Person(stack, org.names["ingeniero"])


def _executions(stack: env.Stack, org: env.Organization) -> int:
    return int(stack.valkey.get(f"{assistant_tool.COUNTER}:{org.id}") or 0)


def _pause(person: env.Person, network: int) -> tuple[str, str]:
    """Question that waits for an approval, and its approval."""
    asked = person.ask(f"[aprobar red={network}]")
    state = person.wait(asked["id"])
    assert state["status"] == "espera_aprobacion", state
    (waiting,) = state["approvals"]
    assert (waiting["tool_name"], waiting["status"]) == (assistant_tool.NAME, "pendiente")
    assert waiting["arguments"]["network_id"] == network
    return asked["id"], waiting["id"]


def _decide(person: env.Person, approval: str, decision: str = "aprobar", password: str = env.PASSWORD):
    return person.http.post(
        f"/assistant/approvals/{approval}/decision", json={"decision": decision, "password": password}
    )


def _final(person: env.Person, question: str) -> dict:
    return person.wait(question, until=("respondida", "bloqueada", "fallida"))


def test_approve_runs_it_once(stack: env.Stack, org, person) -> None:
    before = _executions(stack, org)
    question, approval = _pause(person, org.networks[0])
    assert _executions(stack, org) == before  # nothing runs while it waits
    wrong = _decide(person, approval, password="otra-clave")
    assert wrong.status_code == 403
    assert _decide(person, approval).json()["status"] == "aprobada"
    state = _final(person, question)
    assert (state["status"], state["answer"]) == ("respondida", "Nota de prueba:\n- La nota quedó guardada.")
    assert _executions(stack, org) == before + 1
    for decision in ("aprobar", "rechazar"):  # a decision does not change
        assert _decide(person, approval, decision).status_code == 409
    events = env.ledger(question)
    assert [e["event_type"] for e in events if e["event_type"] in ("aprobacion", "rechazo")] == ["aprobacion"]
    decided = next(e for e in events if e["event_type"] == "aprobacion")
    assert decided["approval"]["reautenticado"] is True and decided["user_id"] == org.users["ingeniero"]
    assert "nota secreta" not in env.json_text(events)


def test_reject_runs_nothing(stack: env.Stack, org, person) -> None:
    before = _executions(stack, org)
    question, approval = _pause(person, org.networks[0])
    assert _decide(person, approval, "rechazar").json()["status"] == "rechazada"
    state = _final(person, question)
    assert (state["status"], state["answer"]) == ("respondida", "No se aprobó: no se hizo nada.")
    assert _executions(stack, org) == before
    assert "rechazo" in [e["event_type"] for e in env.ledger(question)]


def test_two_decisions_at_the_same_time(stack: env.Stack, org, person) -> None:
    before = _executions(stack, org)
    question, approval = _pause(person, org.networks[0])
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: _decide(person, approval), range(4)))
    assert codes == [200, 409, 409, 409]
    assert _final(person, question)["status"] == "respondida"
    assert _executions(stack, org) == before + 1
    assert [e["event_type"] for e in env.ledger(question)].count("aprobacion") == 1


def _a_day_later(approval: str) -> None:
    with without_triggers("assistant_approvals") as db:
        from sqlalchemy import text

        db.execute(
            text("""UPDATE assistant_approvals SET created_at = created_at - interval '25 hours',
                           expires_at = expires_at - interval '25 hours' WHERE id = :i"""),
            {"i": approval},
        )


def test_it_expires_after_24_hours(stack: env.Stack, org, person) -> None:
    before = _executions(stack, org)
    question, approval = _pause(person, org.networks[0])
    _a_day_later(approval)
    assert _decide(person, approval).status_code == 410
    state = person.http.get(f"/assistant/questions/{question}").json()
    assert (state["status"], state["reason"]) == ("fallida", "aprobacion_vencida")
    assert "venció" in state["message"]
    assert _decide(person, approval).status_code == 410
    assert _executions(stack, org) == before
    # Nobody asks or decides: the scheduled task expires it too
    question, approval = _pause(person, org.networks[0])
    _a_day_later(approval)
    from api.tasks.maintenance_tasks import purge_assistant

    with rls.context(rls.SYSTEM):
        assert purge_assistant.run()["expired_approvals"] >= 1
    assert env.stored(question)["reason"] == "aprobacion_vencida"


def test_it_expires_if_the_hydraulic_model_changes(stack: env.Stack, org, person) -> None:
    before = _executions(stack, org)
    question, approval = _pause(person, org.networks[1])
    with rls.context(rls.for_organization(org.id, user_id=org.users["admin"])), owner_session() as db:
        ModelStore(db).promote(
            org.networks[1], env.MODEL_BYTES + b"\n; otro\n", source="importacion", approved_by=org.users["admin"]
        )
    assert _decide(person, approval).status_code == 410
    assert env.stored(question)["reason"] == "aprobacion_vencida"
    assert _executions(stack, org) == before


def _approved_by_hand(org: env.Organization) -> tuple[env.Run, dict]:
    run = env.start_run(org.id, org.users["ingeniero"], "hola")
    arguments = {"network_id": org.networks[0], "note": "x"}
    with owner_session() as db:
        assert approvals.request_approval(
            db,
            organization_id=org.id,
            user_id=run.user_id,
            message_id=run.message_id,
            tool_call_id="c1",
            tool_name=assistant_tool.NAME,
            arguments=arguments,
        )
    owner_sql(
        "UPDATE assistant_approvals SET status = 'aprobada', decided_at = now() WHERE message_id = :m", m=run.message_id
    )
    return run, arguments


def _use(run: env.Run, arguments: dict) -> bool:
    return approvals.use(
        run.organization_id,
        run.user_id,
        run.message_id,
        tool_name=assistant_tool.NAME,
        arguments=arguments,
        input_model=assistant_tool.NoteInput,
    )


def test_it_expires_if_the_rules_change(org, monkeypatch: pytest.MonkeyPatch) -> None:
    run, arguments = _approved_by_hand(org)
    with monkeypatch.context() as patch:
        patch.setattr(approvals, "current_rules_version", lambda db: "R-otra")
        assert not _use(run, arguments)
    assert _use(run, arguments)


def test_the_server_asks_for_the_approval(stack: env.Stack, org) -> None:
    """Even if the worker skipped the pause, the tool does not run: neither without approval, nor twice, nor changed."""
    before = _executions(stack, org)
    run, arguments = _approved_by_hand(org)
    token = env.credential(run)
    changed = env.call_tool(stack, token, assistant_tool.NAME, {**arguments, "note": "otra"})
    assert changed["isError"] and "aprobación" in changed["content"][0]["text"]
    assert env.call_tool(stack, token, assistant_tool.NAME, {**arguments, "urgent": True})["isError"]
    assert not env.call_tool(stack, token, assistant_tool.NAME, arguments)["isError"]
    assert env.call_tool(stack, token, assistant_tool.NAME, arguments)["isError"]
    assert _executions(stack, org) == before + 1
    other = env.credential(env.start_run(org.id, org.users["ingeniero"], "otra ejecución"))
    assert env.call_tool(stack, other, assistant_tool.NAME, arguments)["isError"]


def test_the_database_keeps_the_decision_but_lets_it_be_deleted(org) -> None:
    run, _ = _approved_by_hand(org)
    for change in (
        "status = 'rechazada'",
        "decided_at = now() + interval '1 hour'",
        "arguments = '{}'::jsonb",
        "expires_at = now()",
    ):
        with pytest.raises(IntegrityError, match="aprobacion_inmutable"):
            owner_sql(f"UPDATE assistant_approvals SET {change} WHERE message_id = :m", m=run.message_id)
    owner_sql("UPDATE assistant_approvals SET used_at = now() WHERE message_id = :m", m=run.message_id)
    with pytest.raises(IntegrityError, match="aprobacion_inmutable"):
        owner_sql("UPDATE assistant_approvals SET used_at = now() WHERE message_id = :m", m=run.message_id)
    owner_sql(
        "DELETE FROM assistant_sessions WHERE id = (SELECT session_id FROM assistant_messages WHERE id = :m)",
        m=run.message_id,
    )
    assert not owner_sql("SELECT 1 FROM assistant_approvals WHERE message_id = :m", m=run.message_id)


def test_nobody_else_decides(stack: env.Stack, org, person) -> None:
    question, approval = _pause(person, org.networks[0])
    boss = env.Person(stack, org.names["admin"])
    assert _decide(boss, approval).status_code == 404
    assert _decide(person, str(uuid.uuid4())).status_code == 404
    session = env.stored(question)["session_id"]
    assert person.http.delete(f"/assistant/sessions/{session}").status_code == 204  # the text goes, decided or not
    assert _decide(person, approval).status_code == 404


def test_no_tool_of_the_product_asks_for_approval_yet() -> None:
    from api.services.tools import EXPECTED_TOOL_NAMES, registry

    assert not [name for name in EXPECTED_TOOL_NAMES if registry.get(name).requires_approval]
