# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: who is asking. The credential of a person in ``/mcp/`` cannot be forged, reused or widened (ADR 0021)."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from api.core import assistant_credential as credential
from api.core import rls
from api.core.assistant_credential import Identity
from api.core.security import SECRET_KEY, create_access_token
from api.core.tool_session import organization_session
from api.services.assistant import sessions
from tests import assistant_env as env
from tests.owner_db import owner_sql


@pytest.fixture(scope="module")
def two(stack: env.Stack):
    with env.organization(networks=2) as a, env.organization() as b:
        yield a, b


def _forged(claims: dict, key: str | bytes = SECRET_KEY) -> str:
    return credential.PREFIX + jwt.encode(claims, key, algorithm="HS256")


def _claims(run: sessions.Run, **changes: object) -> dict:
    now = datetime.now(UTC)
    return {
        "iss": credential.ISSUER,
        "aud": credential.AUDIENCE,
        "sub": str(run.user_id),
        "org": run.organization_id,
        "exe": run.message_id,
        "iat": now,
        "exp": now + timedelta(seconds=60),
        **changes,
    }


def test_a_good_credential_works(stack: env.Stack, two) -> None:
    run = env.start_run(two[0].id, two[0].users["ingeniero"], "hola")
    assert env.mcp(stack, env.credential(run), "tools/list").status_code == 200


def test_forged_credentials_are_rejected(stack: env.Stack, two) -> None:
    run = env.start_run(two[0].id, two[0].users["operador"], "hola")
    good = env.credential(run)
    header, _, signature = good.removeprefix(credential.PREFIX).split(".")
    admin_body = _forged(_claims(run, sub=str(two[0].users["admin"]))).split(".")[1]
    for token in (
        _forged(_claims(run)),  # signed with the key of the user sessions
        _forged(_claims(run), "otra-clave-de-treinta-y-dos-bytes!"),
        f"{credential.PREFIX}{header}.{admin_body}.{signature}",  # another person, with the old signature
        credential.PREFIX + jwt.encode(_claims(run), None, algorithm="none"),
        _forged(_claims(run, aud="otra"), credential._KEY),
        _forged({k: v for k, v in _claims(run).items() if k != "exp"}, credential._KEY),
        f"{credential.PREFIX}{run.user_id}",
        credential.PREFIX,
    ):
        assert env.mcp(stack, token, "tools/list").status_code == 401, token
    assert env.mcp(stack, good, "tools/list").status_code == 200


def test_an_expired_credential_is_rejected(stack: env.Stack, two, monkeypatch: pytest.MonkeyPatch) -> None:
    run = env.start_run(two[0].id, two[0].users["operador"], "hola")
    monkeypatch.setattr(credential, "TTL_S", -1)
    assert env.mcp(stack, env.credential(run), "tools/list").status_code == 401


def test_the_credential_only_lasts_while_its_own_question_runs(stack: env.Stack, two) -> None:
    a, b = two
    mine = env.start_run(a.id, a.users["ingeniero"], "mía")
    other = env.start_run(a.id, a.users["operador"], "de otra persona")
    foreign = env.start_run(b.id, b.users["ingeniero"], "de otra organización")
    for identity in (
        Identity(a.id, a.users["ingeniero"], other.message_id),  # execution of somebody else
        Identity(a.id, a.users["ingeniero"], foreign.message_id),  # of another organization
        Identity(b.id, a.users["ingeniero"], mine.message_id),  # with the organization changed
        Identity(a.id, b.users["ingeniero"], mine.message_id),  # with the person changed
        Identity(a.id, a.users["ingeniero"], str(uuid.uuid4())),  # that does not exist
    ):
        assert env.mcp(stack, credential.issue(identity), "tools/list").status_code == 401, identity
    token = env.credential(mine)
    assert env.mcp(stack, token, "tools/list").status_code == 200
    sessions.close(mine, sessions.FAILED, "error_interno")
    assert env.mcp(stack, token, "tools/list").status_code == 401  # the question ended


def test_it_does_not_open_the_api_nor_a_session_opens_the_mcp(stack: env.Stack, two) -> None:
    import httpx2

    run = env.start_run(two[0].id, two[0].users["admin"], "hola")
    token = env.credential(run)
    for bearer in (token, token.removeprefix(credential.PREFIX)):
        answer = httpx2.get(f"{stack.url}/api/v1/networks/", headers={"Authorization": f"Bearer {bearer}"})
        assert answer.status_code == 401
    session = create_access_token({"sub": two[0].names["admin"], "rol": "admin", "org": two[0].id, "sid": "x"})
    for bearer in (session, credential.PREFIX + session):
        assert env.mcp(stack, bearer, "tools/list").status_code == 401


def test_a_header_with_the_user_number_is_ignored(stack: env.Stack, two) -> None:
    """A service account cannot pretend to be a person: it keeps being the service account in the ledger."""
    import httpx2

    from tests.owner_db import owner_session
    from tests.test_e2_mcp import _insert_sa

    with owner_session() as db:
        account, key = _insert_sa(
            db, org_id=two[0].id, user_id=two[0].users["admin"], name="suplanta", scopes=["herramientas:leer"]
        )
    user = str(two[0].users["admin"])
    answer = httpx2.post(
        f"{stack.url}/mcp/",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "verify_signature", "arguments": {"fingerprint": "0" * 64}, "_meta": {"user_id": user}},
        },
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json, text/event-stream",
            "X-User-Id": user,
        },
    )
    assert not answer.json()["result"]["isError"]
    rows = owner_sql("SELECT user_id FROM agent_ledger WHERE service_account_id = :a", a=account)
    assert rows == [(None,)]


def test_a_deactivated_person_and_a_changed_role(stack: env.Stack, two) -> None:
    user, _ = env.add_user(two[0].id, "ingeniero")
    run = env.start_run(two[0].id, user, "hola")
    token = env.credential(run)
    arguments = {"network_id": two[0].networks[0], "pipe_id": env.PIPE}
    owner_sql("UPDATE users SET role_id = (SELECT id FROM roles WHERE name = 'gerencia') WHERE id = :u", u=user)
    assert "Su rol no permite" in env.call_tool(stack, token, "analyze_shutdown", arguments)["content"][0]["text"]
    owner_sql("UPDATE users SET is_active = false WHERE id = :u", u=user)
    assert env.mcp(stack, token, "tools/list").status_code == 401


def test_a_person_limited_to_one_network_does_not_see_the_others(stack: env.Stack, two) -> None:
    """Neither the networks of their organization they do not have, nor the ones of another."""
    a, b = two
    allowed, hidden = a.networks
    user, _ = env.add_user(a.id, "ingeniero", only_network=allowed)
    run = env.start_run(a.id, user, "hola")
    token = env.credential(run)

    def launch(network: int) -> dict:
        return env.call_tool(stack, token, "analyze_shutdown", {"network_id": network, "pipe_id": env.PIPE})

    assert not launch(allowed)["isError"]
    for network in (hidden, b.networks[0]):
        assert launch(network)["isError"], network
    # Somebody without that limit sees both
    free = env.credential(env.start_run(a.id, a.users["ingeniero"], "hola"))
    result = env.call_tool(stack, free, "analyze_shutdown", {"network_id": hidden, "pipe_id": env.PIPE})
    assert not result["isError"]
    # Nor the calculation that the other person launched on the network they cannot see
    task = result["structuredContent"]["task_id"]
    status = env.call_tool(stack, token, "task_status", {"task_id": task})["structuredContent"]
    assert (status["status"], status["summary"], status["source_tool"]) == ("PENDING", None, None)
    assert "Sin registro visible" in status["provenance"]["note"]
    assert sessions.visible_networks(run) == [
        {"id": allowed, "name": owner_sql("SELECT name FROM networks WHERE id = :n", n=allowed)[0][0]}
    ]


def test_sessions_are_personal_in_the_database(two) -> None:
    """Row-level security, without going through the API: not even an administrator of the same organization."""
    a, b = two
    run = env.start_run(a.id, a.users["operador"], "es mía")
    from sqlalchemy import text

    def seen(organization: int, user: int | None) -> int:
        with organization_session(organization, user_id=user) as db:
            return db.execute(
                text("SELECT count(*) FROM assistant_messages WHERE id = :i"), {"i": run.message_id}
            ).scalar_one()

    assert seen(a.id, a.users["operador"]) == 1
    assert seen(a.id, a.users["admin"]) == 0
    assert seen(a.id, None) == 0
    assert seen(b.id, b.users["admin"]) == 0
    assert seen(b.id, a.users["operador"]) == 0
    with rls.context(rls.CLOSED), pytest.raises(Exception):  # noqa: B017, PT011 - no context, no access
        env.start_run(a.id, a.users["operador"], "x") and seen(a.id, None) / 0


def test_forged_credentials_lock_the_address(stack: env.Stack, two) -> None:
    """Twenty attempts, as with the keys of the service accounts. The counter is cleared at the end."""
    from api.core import sessions as valkey

    key = f"{valkey.PREFIX}:servicio:fallos:ip:127.0.0.1"
    try:
        codes = [env.mcp(stack, credential.PREFIX + "x", "tools/list").status_code for _ in range(25)]
        assert codes[0] == 401 and codes[-1] == 429
        assert owner_sql("SELECT count(*) FROM access_logs WHERE action = 'credencial_asistente_rechazada'")[0][0]
    finally:
        for found in stack.valkey.scan_iter(f"{valkey.PREFIX}:servicio:*"):
            stack.valkey.delete(found)
        assert not stack.valkey.exists(key)
    time.sleep(0.1)
