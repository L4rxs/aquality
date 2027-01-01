# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: the assistant gives no more permissions than the application (ADR 0021). One case per role and tool."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from api.services.tools import EXPECTED_TOOL_NAMES
from api.services.tools.access import EVERYONE, TOOL_ACCESS, roles_of
from tests import assistant_env as env

TOOLS = sorted(EXPECTED_TOOL_NAMES)


def _roles(dependant) -> set[str] | None:
    """Roles asked for by ``require_role`` in the dependencies of a route; None if it is public."""
    found = getattr(dependant.call, "roles_permitidos", None)
    if found is not None:
        return set(found)
    return next((roles for d in dependant.dependencies if (roles := _roles(d)) is not None), None)


def _real_roles(method: str, route: str) -> set[str]:
    from tests.test_f02_access_security import _api_routes

    found = [r for m, r in _api_routes() if r.path == route and m == method]
    assert len(found) == 1, (method, route)
    roles = _roles(found[0].dependant)
    return set(EVERYONE) if roles is None else roles


def test_every_tool_is_in_the_table() -> None:
    assert set(TOOL_ACCESS) - {"write_test_note"} == set(EXPECTED_TOOL_NAMES)
    assert roles_of("otra") == frozenset()


@pytest.mark.parametrize("tool", TOOLS)
def test_the_table_has_the_roles_of_the_real_route(tool: str) -> None:
    access = TOOL_ACCESS[tool]
    assert set(access.roles) == _real_roles(access.method, access.route)


@pytest.fixture(scope="module")
def people(stack: env.Stack) -> Iterator[dict[str, env.Run]]:
    with env.organization(networks=0) as org:
        yield {role: env.start_run(org.id, user, "prueba de roles") for role, user in org.users.items()}


@pytest.mark.parametrize("role", env.ROLES)
def test_the_list_only_has_what_the_role_may_use(stack: env.Stack, people: dict[str, env.Run], role: str) -> None:
    answer = env.mcp(stack, env.credential(people[role]), "tools/list")
    listed = {tool["name"] for tool in answer.json()["result"]["tools"]}
    assert listed - {"write_test_note"} == {tool for tool in TOOLS if role in roles_of(tool)}


@pytest.mark.parametrize("role", env.ROLES)
@pytest.mark.parametrize("tool", TOOLS)
def test_the_server_checks_the_role_in_the_call(
    stack: env.Stack, people: dict[str, env.Run], role: str, tool: str
) -> None:
    """Calling a tool that is not in the list is refused too. Without arguments: no allowed tool gets to run."""
    result = env.call_tool(stack, env.credential(people[role]), tool, {"sobra": 1})
    assert result["isError"]
    refused = "Su rol no permite" in result["content"][0]["text"]
    assert refused == (role not in roles_of(tool))
    last = env.ledger(people[role].message_id)[-1]
    assert last["detail"]["error_code"] == ("role_not_allowed" if refused else "invalid_arguments")
    assert (last["tool_name"], last["user_id"], last["service_account_id"]) == (tool, people[role].user_id, None)


def test_management_reads_shutdowns_but_does_not_launch_them() -> None:
    assert "gerencia" not in roles_of("analyze_shutdown")
    assert "gerencia" in roles_of("task_status")
