# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Environment of the assistant tests (E3a): the real API, the ``agents`` worker and a simulation worker.

The three run as processes of their own, with the same database as the suite and another Valkey database, so that
another worker of the same machine does not take their tasks. Nothing is simulated except the language model.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import pytest
import redis
from sqlalchemy import text

from api.core import assistant_credential, rls
from api.core.security import hash_password
from api.services.assistant import sessions as assistant_sessions
from api.services.assistant.sessions import Run
from api.services.model_versions import ModelStore
from core.config import settings
from tests.access_log_util import delete_organization_logs
from tests.owner_db import owner_session, owner_sql
from tests.test_e2_tool_contracts import _cleanup_org

# They only work before the library of the model is imported
for _name, _value in (
    ("PYDANTIC_AI_NO_VERSION_CHECK", "1"),
    ("PYDANTIC_AI_NO_BANNER", "1"),
    ("FASTMCP_CHECK_FOR_UPDATES", "off"),
):
    os.environ.setdefault(_name, _value)

ROOT = Path(__file__).resolve().parent.parent
MODEL_BYTES = (ROOT / "epanet/modelos/cerete/red_activa.inp").read_bytes()
VALKEY_DB = 11
PASSWORD = "Clave-de-Prueba-1"  # noqa: S105
ROLES = ("admin", "gerencia", "ingeniero", "operador")
PIPE = "P_MATRIZ_01"


@dataclass
class Stack:
    url: str
    valkey: redis.Redis
    logs: Path

    def everything_logged(self) -> str:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in self.logs.iterdir())

    def everything_in_valkey(self) -> bytes:
        """Every value there is now, whatever its type."""
        readers = {
            b"string": self.valkey.get,
            b"list": lambda key: self.valkey.lrange(key, 0, -1),
            b"hash": self.valkey.hgetall,
            b"set": self.valkey.smembers,
            b"zset": lambda key: self.valkey.zrange(key, 0, -1),
        }
        return repr([(key, readers[self.valkey.type(key)](key)) for key in self.valkey.scan_iter("*")]).encode()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _valkey_url() -> str:
    return f"{settings.redis_url.rsplit('/', 1)[0]}/{VALKEY_DB}"


@pytest.fixture(scope="session")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    port = _free_port()
    logs = tmp_path_factory.mktemp("asistente")
    valkey = redis.Redis.from_url(_valkey_url())
    valkey.flushdb()
    env = {
        **os.environ,
        "PYTHONPATH": f"{ROOT / 'src'}:{ROOT}",
        "REDIS_URL": _valkey_url(),
        "ASSISTANT_ENABLED": "true",
        "ASSISTANT_PROVIDER": "local",
        "ASSISTANT_MODEL_URL": "http://127.0.0.1:9/v1",
        "ASSISTANT_MODEL_NAME": "guionizado",
        "ASSISTANT_MCP_URL": f"http://127.0.0.1:{port}/mcp/",
        "ASSISTANT_TASK_TIMEOUT_S": "60",
        "CELERY_PRECALENTAR": "0",
        "PYDANTIC_AI_NO_VERSION_CHECK": "1",
        "PYDANTIC_AI_NO_BANNER": "1",
        "FASTMCP_CHECK_FOR_UPDATES": "off",
    }
    env.pop("RLS_POR_DEFECTO", None)  # as in production: without a context, closed
    worker = ("worker", "--concurrency=1", "--loglevel=info")
    commands = {
        "api": (sys.executable, "-m", "tests.assistant_server", str(port)),
        "agents": (sys.executable, "-m", "celery", "-A", "tests.assistant_worker", *worker, "--queues=agents"),
        "simulation": (
            *(sys.executable, "-m", "celery", "-A", "core.celery_app", *worker),
            "--queues=simulation_interactive,default",
        ),
    }
    processes = []
    try:
        for name, command in commands.items():
            extra = ("-n", f"{name}-{port}@%h") if name != "api" else ()
            with (logs / f"{name}.log").open("wb") as out:
                processes.append(
                    subprocess.Popen([*command, *extra], cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT)
                )
        result = Stack(f"http://127.0.0.1:{port}", valkey, logs)
        _wait_until_ready(result, processes)
        yield result
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
        valkey.flushdb()
        valkey.close()


def _wait_until_ready(stack: Stack, processes: list[subprocess.Popen[bytes]]) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        assert all(p.poll() is None for p in processes), stack.everything_logged()[-4000:]
        ready = sum(log.read_text(errors="replace").count(" ready.") for log in stack.logs.iterdir())
        try:
            if ready >= 2 and httpx2.get(f"{stack.url}/openapi.json", timeout=5).status_code < 500:
                return
        except httpx2.HTTPError:
            pass
        time.sleep(0.5)
    raise AssertionError(f"El entorno no arrancó: {stack.everything_logged()[-4000:]}")


@dataclass
class Organization:
    id: int
    networks: list[int]
    users: dict[str, int]
    names: dict[str, str]


def add_user(organization_id: int, role: str, *, only_network: int | None = None) -> tuple[int, str]:
    name = f"asistente_{role}_{uuid.uuid4().hex[:10]}"
    user_id = owner_sql(
        """INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id)
           VALUES (:u, :u || '@ejemplo.invalid', :h, 'Persona de prueba', (SELECT id FROM roles WHERE name = :r), true, :o)
           RETURNING id""",
        u=name,
        h=hash_password(PASSWORD),
        r=role,
        o=organization_id,
    )[0][0]
    if only_network is not None:
        owner_sql("INSERT INTO user_networks (user_id, network_id) VALUES (:u, :n)", u=user_id, n=only_network)
    return int(user_id), name


def _add_network(organization_id: int, approver: int) -> int:
    with owner_session() as db:
        code = f"asistente_{uuid.uuid4().hex[:10]}"
        network = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active, is_demo, organization_id)"
                " VALUES (:c, :c, true, false, :o) RETURNING id"
            ),
            {"c": code, "o": organization_id},
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active)"
                " VALUES (:n, 'N1', 'junction', 10, true), (:n, 'N2', 'junction', 10, true)"
            ),
            {"n": network},
        )
        db.execute(
            text(
                "INSERT INTO pipes (network_id, id, start_node, end_node, length_m, diameter_mm, roughness, type,"
                " is_active) VALUES (:n, :p, 'N1', 'N2', 100, 150, 130, 'pipe', true)"
            ),
            {"n": network, "p": PIPE},
        )
    with rls.context(rls.for_organization(organization_id, user_id=approver)), owner_session() as db:
        ModelStore(db).promote(network, MODEL_BYTES, source="importacion", approved_by=approver)
    return int(network)


@contextmanager
def organization(networks: int = 1) -> Iterator[Organization]:
    """A fictitious organization with one person per role. Everything it creates is deleted at the end."""
    code = f"asis_{uuid.uuid4().hex[:10]}"
    org_id = int(owner_sql("INSERT INTO organizations (code, name) VALUES (:c, :c) RETURNING id", c=code)[0][0])
    try:
        people = {role: add_user(org_id, role) for role in ROLES}
        yield Organization(
            org_id,
            [_add_network(org_id, people["admin"][0]) for _ in range(networks)],
            {role: person[0] for role, person in people.items()},
            {role: person[1] for role, person in people.items()},
        )
    finally:
        delete_organization_logs(org_id)
        with owner_session() as db:
            db.execute(text("DELETE FROM assistant_sessions WHERE organization_id = :o"), {"o": org_id})
            db.execute(text("DELETE FROM assistant_settings WHERE organization_id = :o"), {"o": org_id})
            db.execute(text("DELETE FROM async_tasks WHERE organization_id = :o"), {"o": org_id})
            db.execute(
                text("DELETE FROM user_networks WHERE user_id IN (SELECT id FROM users WHERE organization_id = :o)"),
                {"o": org_id},
            )
            _cleanup_org(db, org_id)


def start_run(organization_id: int, user_id: int, question: str) -> Run:
    """A question already taken by a worker, to call the orchestrator inside the test."""
    session = owner_sql(
        "INSERT INTO assistant_sessions (organization_id, user_id, fingerprint_key) VALUES (:o, :u, :k) RETURNING id",
        o=organization_id,
        u=user_id,
        k=secrets.token_bytes(32),
    )[0][0]
    message = owner_sql(
        """INSERT INTO assistant_messages (session_id, organization_id, user_id, question, task_id)
           VALUES (:s, :o, :u, :q, 'prueba') RETURNING id""",
        s=session,
        o=organization_id,
        u=user_id,
        q=question,
    )[0][0]
    run = assistant_sessions.claim(organization_id, user_id, str(message), "prueba", redelivered=False)
    assert run is not None
    return run


def stored(message_id: object) -> dict[str, Any]:
    """The row of a question, read by the owner."""
    with owner_session() as db:
        row = db.execute(text("SELECT * FROM assistant_messages WHERE id = :i"), {"i": str(message_id)})
        return dict(row.mappings().one())


def ledger(message_id: object) -> list[dict[str, Any]]:
    with owner_session() as db:
        rows = db.execute(
            text("SELECT * FROM agent_ledger WHERE execution_id = :i ORDER BY chain_position"), {"i": str(message_id)}
        )
        return [dict(row) for row in rows.mappings()]


class Person:
    """Someone who uses the real API with their password."""

    def __init__(self, stack: Stack, name: str) -> None:
        self.http = httpx2.Client(base_url=f"{stack.url}/api/v1", timeout=30)
        answer = self.http.post("/auth/login", data={"username": name, "password": PASSWORD})
        assert answer.status_code == 200, answer.text

    def ask(self, question: str) -> dict[str, Any]:
        session = self.http.post("/assistant/sessions").json()["id"]
        answer = self.http.post(f"/assistant/sessions/{session}/questions", json={"question": question})
        assert answer.status_code == 202, answer.text
        return dict(answer.json())

    def wait(self, question_id: str, *, until: tuple[str, ...] = (), seconds: float = 60) -> dict[str, Any]:
        """Polls until the question ends, or reaches one of ``until``."""
        final = until or ("respondida", "bloqueada", "fallida", "espera_aprobacion")
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            state = self.http.get(f"/assistant/questions/{question_id}").json()
            if state["status"] in final:
                return dict(state)
            time.sleep(0.3)
        raise AssertionError(f"La pregunta no terminó: {state['status']}")


def credential(run: Run) -> str:
    return assistant_credential.issue(assistant_credential.Identity(run.organization_id, run.user_id, run.message_id))


def mcp(stack: Stack, token: str, method: str, **params: Any) -> httpx2.Response:
    """One raw request to the real ``/mcp/``."""
    return httpx2.post(
        f"{stack.url}/mcp/",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"},
        timeout=40,
    )


def call_tool(stack: Stack, token: str, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    answer = mcp(stack, token, "tools/call", name=tool, arguments=arguments)
    assert answer.status_code == 200, answer.text
    return dict(answer.json()["result"])


def find_in_database(needle: str) -> dict[str, int]:
    """Tables, of the whole database, with a row that has this text in any of its columns."""
    with owner_session() as db:
        tables = db.execute(
            text("""SELECT c.relname FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace
                       AND c.relkind = 'r' AND c.relpersistence = 'p' ORDER BY 1""")
        ).scalars()
        found = {
            table: db.execute(
                text(f"SELECT count(*) FROM {table} t WHERE position(:n IN t::text) > 0"),  # noqa: S608
                {"n": needle},
            ).scalar_one()
            for table in tables.all()
        }
    return {table: int(count) for table, count in found.items() if count}


def json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)
