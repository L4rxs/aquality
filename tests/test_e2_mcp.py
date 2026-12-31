# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2b: Comprehensive tests for the internal MCP server (/mcp/), new tools/ledger HTTP endpoints,
Caddy non-exposure, MCP_ENABLED=false, timeout/fail-closed guarantees, and Celery idempotency.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx2
import pytest
import redis
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import text

from api.core import rls, sessions
from api.core.security import create_access_token, hash_password
from api.core.service_accounts import COMPUTE_TOOLS, READ_TOOLS, WRITE_TELEMETRY, generate_key
from api.main import app
from api.mcp.rate_limit import reset_rate_limit
from api.mcp.server import build_mcp_server
from api.services import agent_ledger
from api.services.agent_ledger import AgentLedgerWriteError
from api.services.model_versions import ModelStore
from api.services.tools import EXPECTED_TOOL_NAMES, ToolDefinition, ToolInput, ToolOutput, ToolRegistry, registry
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance
from tests.access_log_util import delete_organization_logs
from tests.owner_db import owner_session
from tests.test_e2_tool_contracts import _cleanup_org, _seed_org_and_user

ROOT = Path(__file__).resolve().parent.parent
MODEL_BYTES = (ROOT / "epanet/modelos/cerete/red_activa.inp").read_bytes()


def _insert_sa(
    db: Any,
    *,
    org_id: int,
    user_id: int,
    name: str,
    scopes: list[str],
    revoked: bool = False,
    expired: bool = False,
) -> tuple[int, str]:
    raw_key, sha, prefix = generate_key()
    revoked_at = datetime.now(UTC) - timedelta(minutes=5) if revoked else None
    revoked_by = user_id if revoked else None
    revocation_reason = "Revocada en prueba" if revoked else None
    expires_at = datetime.now(UTC) - timedelta(minutes=5) if expired else None
    sa_id = int(
        db.execute(
            text(
                "INSERT INTO service_accounts "
                "(organization_id, name, token_sha256, token_prefix, scopes, created_by, "
                "revoked_at, revoked_by, revocation_reason, expires_at) "
                "VALUES (:o, :n, :h, :p, :s, :u, :rev, :rby, :rreas, :exp) RETURNING id"
            ),
            {
                "o": org_id,
                "n": name,
                "h": sha,
                "p": prefix,
                "s": scopes,
                "u": user_id,
                "rev": revoked_at,
                "rby": revoked_by,
                "rreas": revocation_reason,
                "exp": expires_at,
            },
        ).scalar_one()
    )
    return sa_id, raw_key


def _insert_user(db: Any, *, org_id: int, role_name: str, suffix: str) -> tuple[int, str]:
    role_id = int(db.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": role_name}).scalar_one())
    username = f"mcp_{role_name}_{suffix}"
    uid = int(
        db.execute(
            text(
                "INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id) "
                "VALUES (:u, :e, :h, :fn, :r, true, :o) RETURNING id"
            ),
            {
                "u": username,
                "e": f"{username}@ejemplo.invalid",
                "h": hash_password("TestPass123!"),
                "fn": f"Usuario {role_name}",
                "r": role_id,
                "o": org_id,
            },
        ).scalar_one()
    )
    return uid, username


def _user_bearer(user_id: int, username: str, role: str, org_id: int) -> str:
    sid, _ = sessions.create_session(user_id)
    return create_access_token({"sub": username, "rol": role, "org": org_id, "sid": sid})


def _clear_service_ip_lockout(ip: str = "127.0.0.1") -> None:
    cli = sessions.redis_client()
    cli.delete(f"{sessions.PREFIX}:servicio:fallos:ip:{ip}")
    cli.delete(f"{sessions.PREFIX}:servicio:aviso:bloqueo:{ip}")


@pytest.fixture
def mcp_env() -> Iterator[dict[str, Any]]:
    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_id, ing_id = _seed_org_and_user(db, f"mcp_{suffix}")
        admin_id, admin_user = _insert_user(db, org_id=org_id, role_name="admin", suffix=suffix)
        op_id, op_user = _insert_user(db, org_id=org_id, role_name="operador", suffix=suffix)
        ger_id, ger_user = _insert_user(db, org_id=org_id, role_name="gerencia", suffix=suffix)
        ing_user = str(db.execute(text("SELECT username FROM users WHERE id = :i"), {"i": ing_id}).scalar_one())

        sa_full_id, key_full = _insert_sa(
            db, org_id=org_id, user_id=admin_id, name=f"MCP Full {suffix}", scopes=[READ_TOOLS, COMPUTE_TOOLS]
        )
        sa_read_id, key_read = _insert_sa(
            db, org_id=org_id, user_id=admin_id, name=f"MCP Read {suffix}", scopes=[READ_TOOLS]
        )
        sa_tel_id, key_tel = _insert_sa(
            db, org_id=org_id, user_id=admin_id, name=f"MCP Tel {suffix}", scopes=[WRITE_TELEMETRY]
        )
        _, key_revoked = _insert_sa(
            db, org_id=org_id, user_id=admin_id, name=f"MCP Rev {suffix}", scopes=[READ_TOOLS], revoked=True
        )
        _, key_expired = _insert_sa(
            db, org_id=org_id, user_id=admin_id, name=f"MCP Exp {suffix}", scopes=[READ_TOOLS], expired=True
        )

        # Inactive organization + its key
        inactive_org_id = int(
            db.execute(
                text("INSERT INTO organizations (code, name, is_active) VALUES (:c, :n, false) RETURNING id"),
                {"c": f"inact_{suffix}", "n": f"Org Inactiva {suffix}"},
            ).scalar_one()
        )
        _, key_inactive_org = _insert_sa(
            db, org_id=inactive_org_id, user_id=admin_id, name=f"MCP Inact {suffix}", scopes=[READ_TOOLS]
        )

        # Network with real promoted model for Celery idempotency test
        net_id = int(
            db.execute(
                text(
                    "INSERT INTO networks (code, name, is_active, is_demo, organization_id) "
                    "VALUES (:c, :c, true, false, :o) RETURNING id"
                ),
                {"c": f"mcp_net_{suffix}", "o": org_id},
            ).scalar_one()
        )
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active) "
                "VALUES (:r, 'N1', 'junction', 10, true), (:r, 'N2', 'junction', 10, true)"
            ),
            {"r": net_id},
        )
        db.execute(
            text(
                "INSERT INTO pipes (network_id, id, start_node, end_node, length_m, diameter_mm, roughness, type, is_active) "
                "VALUES (:r, 'P_MATRIZ_01', 'N1', 'N2', 100, 150, 130, 'pipe', true)"
            ),
            {"r": net_id},
        )
        db.commit()

    with rls.context(rls.for_organization(org_id, user_id=admin_id)), owner_session() as db:
        ModelStore(db).promote(net_id, MODEL_BYTES, source="importacion", approved_by=admin_id)
        db.commit()

    for sid_val in (sa_full_id, sa_read_id, sa_tel_id):
        reset_rate_limit(sid_val)
    _clear_service_ip_lockout("127.0.0.1")

    try:
        yield {
            "org_id": org_id,
            "inactive_org_id": inactive_org_id,
            "net_id": net_id,
            "admin_token": _user_bearer(admin_id, admin_user, "admin", org_id),
            "ing_token": _user_bearer(ing_id, ing_user, "ingeniero", org_id),
            "op_token": _user_bearer(op_id, op_user, "operador", org_id),
            "ger_token": _user_bearer(ger_id, ger_user, "gerencia", org_id),
            "sa_full_id": sa_full_id,
            "sa_read_id": sa_read_id,
            "key_full": key_full,
            "key_read": key_read,
            "key_tel": key_tel,
            "key_revoked": key_revoked,
            "key_expired": key_expired,
            "key_inactive_org": key_inactive_org,
        }
    finally:
        for sid_val in (sa_full_id, sa_read_id, sa_tel_id):
            reset_rate_limit(sid_val)
        _clear_service_ip_lockout("127.0.0.1")
        delete_organization_logs(org_id)
        delete_organization_logs(inactive_org_id)
        with owner_session() as db:
            _cleanup_org(db, org_id)
            _cleanup_org(db, inactive_org_id)


def _ledger_rows_for_org(org_id: int) -> list[dict[str, Any]]:
    with owner_session() as db:
        rows = (
            db.execute(
                text(
                    "SELECT id, chain_position, execution_id, event_type, service_account_id, "
                    "tool_name, is_error, detail FROM agent_ledger "
                    "WHERE organization_id = :o ORDER BY chain_position ASC"
                ),
                {"o": org_id},
            )
            .mappings()
            .all()
        )
        return [dict(r) for r in rows]


def test_mcp_http_auth_host_body_rate_limit_and_valkey_503(
    mcp_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://api:8000",
            ) as cli:
                # POST /mcp without trailing slash -> 307 redirect to /mcp/
                r_redir = await cli.post("/mcp", json=payload, headers={"Host": "api:8000"})
                assert r_redir.status_code == 307

                # Only POST: an authenticated GET must not leave an event stream open
                for method in ("GET", "PUT", "DELETE"):
                    r_405 = await asyncio.wait_for(
                        cli.request(
                            method,
                            "/mcp/",
                            headers={
                                "Host": "api:8000",
                                "Accept": "application/json, text/event-stream",
                                "Authorization": f"Bearer {mcp_env['key_full']}",
                            },
                        ),
                        timeout=5,
                    )
                    assert r_405.status_code == 405, method
                    assert r_405.headers["allow"] == "POST"

                # 401 without key
                r_no_key = await cli.post("/mcp/", json=payload, headers={"Host": "api:8000"})
                assert r_no_key.status_code == 401

                # 401 fake key, revoked, expired, inactive org, user Bearer JWT, user cookie
                for bad_headers in [
                    {"Authorization": "Bearer aqs_fake_invalid_key_12345"},
                    {"Authorization": f"Bearer {mcp_env['key_revoked']}"},
                    {"Authorization": f"Bearer {mcp_env['key_expired']}"},
                    {"Authorization": f"Bearer {mcp_env['key_inactive_org']}"},
                    {"Authorization": f"Bearer {mcp_env['admin_token']}"},
                    {"Cookie": f"access_token={mcp_env['admin_token']}"},
                ]:
                    r_bad = await cli.post("/mcp/", json=payload, headers={"Host": "api:8000", **bad_headers})
                    assert r_bad.status_code == 401, (bad_headers, r_bad.status_code, r_bad.text)

                # 403 valid key without herramientas:leer (only telemetria:escribir)
                r_403 = await cli.post(
                    "/mcp/",
                    json=payload,
                    headers={"Host": "api:8000", "Authorization": f"Bearer {mcp_env['key_tel']}"},
                )
                assert r_403.status_code == 403
                assert "insufficient_scope" in r_403.headers.get("www-authenticate", "")

                # 421 disallowed Host header
                r_421 = await cli.post(
                    "/mcp/",
                    json=payload,
                    headers={"Host": "evil.example:8000", "Authorization": f"Bearer {mcp_env['key_full']}"},
                )
                assert r_421.status_code == 421

                # 413 body > 256 KiB
                big_body = b'{"x":"' + (b"a" * (270 * 1024)) + b'"}'
                r_413 = await cli.post(
                    "/mcp/",
                    content=big_body,
                    headers={
                        "Host": "api:8000",
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {mcp_env['key_full']}",
                    },
                )
                assert r_413.status_code == 413

                # 429 per-account rate limit with Retry-After
                from core.config import settings as cfg

                monkeypatch.setattr(cfg, "mcp_calls_per_minute", 2)
                reset_rate_limit(mcp_env["sa_full_id"])
                for _ in range(2):
                    r_ok = await cli.post(
                        "/mcp/",
                        json=payload,
                        headers={"Host": "api:8000", "Authorization": f"Bearer {mcp_env['key_full']}"},
                    )
                    assert r_ok.status_code != 429
                r_429 = await cli.post(
                    "/mcp/",
                    json=payload,
                    headers={"Host": "api:8000", "Authorization": f"Bearer {mcp_env['key_full']}"},
                )
                assert r_429.status_code == 429
                assert int(r_429.headers["retry-after"]) >= 1
                reset_rate_limit(mcp_env["sa_full_id"])

                # 503 when Valkey fails
                def _broken_redis() -> Any:
                    class _Broken:
                        def get(self, *_a: Any, **_kw: Any) -> Any:
                            raise redis.ConnectionError("Valkey caído")

                        def eval(self, *_a: Any, **_kw: Any) -> Any:
                            raise redis.ConnectionError("Valkey caído")

                    return _Broken()

                monkeypatch.setattr(sessions, "redis_client", _broken_redis)
                r_503 = await cli.post(
                    "/mcp/",
                    json=payload,
                    headers={"Host": "api:8000", "Authorization": f"Bearer {mcp_env['key_full']}"},
                )
                assert r_503.status_code == 503

    asyncio.run(_run())


def test_mcp_ip_lockout_and_access_log_recording(mcp_env: dict[str, Any]) -> None:
    fake_ip = "198.51.100.77"
    _clear_service_ip_lockout(fake_ip)
    payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app, client=(fake_ip, 50000)),
                base_url="http://api:8000",
            ) as cli:
                for _ in range(sessions.SERVICE_MAX_FAILURES):
                    r = await cli.post(
                        "/mcp/",
                        json=payload,
                        headers={"Host": "api:8000", "Authorization": "Bearer aqs_bad_key_lockout_test"},
                    )
                    assert r.status_code == 401

                # 21st attempt from the same IP must be locked out with 429 + Retry-After
                r_locked = await cli.post(
                    "/mcp/",
                    json=payload,
                    headers={"Host": "api:8000", "Authorization": f"Bearer {mcp_env['key_full']}"},
                )
                assert r_locked.status_code == 429
                assert int(r_locked.headers["retry-after"]) >= 1

    try:
        asyncio.run(_run())
        with owner_session() as db:
            rejected = int(
                db.execute(
                    text("SELECT COUNT(*) FROM access_logs WHERE action = 'cuenta_servicio_rechazada' AND ip = :ip"),
                    {"ip": fake_ip},
                ).scalar_one()
            )
            assert rejected >= sessions.SERVICE_MAX_FAILURES
    finally:
        _clear_service_ip_lockout(fake_ip)


def test_mcp_tools_list_and_is_error_events_recorded_in_ledger(mcp_env: dict[str, Any]) -> None:
    unknown_name = "persona.ficticia@ejemplo.invalid 3000000000"

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            # 1. tools/list with full-scope key
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://api:8000",
                headers={"Authorization": f"Bearer {mcp_env['key_full']}", "Host": "api:8000"},
            ) as http_full:
                async with Client(streamable_http_client("http://api:8000/mcp/", http_client=http_full)) as client:
                    listed = await client.list_tools()
                    by_name = {t.name: t for t in listed.tools}
                    assert set(by_name.keys()) == EXPECTED_TOOL_NAMES

                    for definition in registry.all():
                        tool = by_name[definition.name]
                        meta = tool.meta or {}
                        assert meta["aquality/version"] == definition.version
                        assert meta["aquality/level"] == definition.level
                        assert meta["aquality/scope"] == definition.scope
                        assert meta["aquality/mode"] == definition.mode
                        assert meta["aquality/requires_approval"] == definition.requires_approval
                        # Published schema is the registry's own, including the ban on unknown arguments
                        assert tool.input_schema == definition.input_model.model_json_schema()
                        assert tool.input_schema["additionalProperties"] is False
                        assert tool.output_schema == definition.output_model.model_json_schema()

                    # Unknown argument (`cedula`) -> isError + recorded in agent_ledger
                    res_extra = await client.call_tool(
                        "query_regulation", {"parameter": "presion", "cedula": "1020304050"}
                    )
                    assert res_extra.is_error

                    # Invalid input value -> isError + recorded in agent_ledger
                    res_invalid = await client.call_tool("simulate_network", {"network_id": -5})
                    assert res_invalid.is_error

                    # Unknown tool -> isError + recorded in agent_ledger
                    res_unknown = await client.call_tool(unknown_name, {"foo": "bar"})
                    assert res_unknown.is_error
                    # A NUL character cannot be stored as text: it must still leave its event
                    res_nul = await client.call_tool("a\x00b", {})
                    assert res_nul.is_error
                    assert "Herramienta desconocida" in res_nul.content[0].text

            # 2. Missing scope (herramientas:calcular) with read-only key -> isError + recorded in agent_ledger
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://api:8000",
                headers={"Authorization": f"Bearer {mcp_env['key_read']}", "Host": "api:8000"},
            ) as http_read:
                async with Client(streamable_http_client("http://api:8000/mcp/", http_client=http_read)) as client:
                    res_scope = await client.call_tool("simulate_network", {"network_id": mcp_env["net_id"]})
                    assert res_scope.is_error

    asyncio.run(_run())

    rows = _ledger_rows_for_org(mcp_env["org_id"])
    codes = [(r["tool_name"], r["is_error"], (r["detail"] or {}).get("error_code")) for r in rows]
    assert ("query_regulation", True, "invalid_arguments") in codes
    assert ("simulate_network", True, "invalid_arguments") in codes
    unknown = [r for r in rows if (r["detail"] or {}).get("error_code") == "unknown_tool"]
    assert [r["tool_name"] for r in unknown] == ["desconocida", "desconocida"]
    assert unknown[0]["detail"]["requested_name_sha256"] == agent_ledger.sha256_text(unknown_name)
    assert "persona.ficticia" not in str(rows), "El texto del cliente nunca queda en el registro inmutable"
    assert ("simulate_network", True, "insufficient_scope") in codes


def test_mcp_sync_timeout_records_error_and_marks_late_completion(mcp_env: dict[str, Any]) -> None:
    class _SlowIn(ToolInput):
        delay_s: float

    class _SlowOut(ToolOutput):
        done: bool

    def _run_slow(inp: _SlowIn, _org_id: int) -> _SlowOut:
        time.sleep(inp.delay_s)
        return _SlowOut(
            done=True,
            provenance=build_provenance(
                tool_name="slow_probe",
                tool_version="1.0.0",
                engine_version=SQL_ENGINE_VERSION,
                classification="sin_datos",
            ),
        )

    custom_reg = ToolRegistry()
    custom_reg.register(
        ToolDefinition(
            name="slow_probe",
            title="Sonda lenta",
            description="Herramienta de prueba para tiempo agotado.",
            version="1.0.0",
            input_model=_SlowIn,
            output_model=_SlowOut,
            scope="herramientas:leer",
            level="A0",
            mode="sincrona",
            read_only=True,
            requires_approval=False,
            execute=_run_slow,
        )
    )
    server, guarded = build_mcp_server(custom_reg, sync_timeout_s=0.15)
    mini = FastAPI()
    mini.mount("/mcp", guarded)

    async def _run() -> None:
        async with server.session_manager.run():
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=mini),
                base_url="http://api:8000",
                headers={"Authorization": f"Bearer {mcp_env['key_full']}", "Host": "api:8000"},
            ) as cli:
                async with Client(streamable_http_client("http://api:8000/mcp/", http_client=cli)) as client:
                    res = await client.call_tool("slow_probe", {"delay_s": 0.4})
                    assert res.is_error
                    assert "tiempo máximo" in res.content[0].text.lower()
            # Wait for the abandoned worker thread to finish
            await asyncio.sleep(0.45)

    asyncio.run(_run())

    rows = [r for r in _ledger_rows_for_org(mcp_env["org_id"]) if r["tool_name"] == "slow_probe"]
    assert len(rows) == 2
    assert all(r["is_error"] is True for r in rows), "El hilo tardío nunca debe registrar éxito"
    error_codes = {(r["detail"] or {}).get("error_code") for r in rows}
    assert error_codes == {"timeout", "timeout_late_completion"}
    # Both share the exact same execution_id
    assert len({str(r["execution_id"]) for r in rows}) == 1


def test_mcp_ledger_write_failure_fails_closed_without_delivering_result(
    mcp_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(**_kwargs: Any) -> dict[str, Any]:
        raise AgentLedgerWriteError("Fallo simulado de bitácora")

    monkeypatch.setattr(agent_ledger, "record_event", _boom)

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://api:8000",
                headers={"Authorization": f"Bearer {mcp_env['key_full']}", "Host": "api:8000"},
            ) as cli:
                async with Client(streamable_http_client("http://api:8000/mcp/", http_client=cli)) as client:
                    res = await client.call_tool("query_regulation", {"parameter": "presion"})
                    assert res.is_error
                    assert res.structured_content is None
                    assert "no se entrega el resultado" in res.content[0].text.lower()

    asyncio.run(_run())


def test_caddyfile_does_not_expose_mcp_and_mcp_disabled_mounts_nothing() -> None:
    caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
    api_matcher = re.search(r"@api\s+path\s+(.+)", caddy)
    assert api_matcher is not None
    paths = api_matcher.group(1).split()
    assert not any("/mcp" in p for p in paths), f"Caddyfile no debe publicar /mcp/: {paths}"

    # Verify MCP_ENABLED=false does not mount /mcp in a fresh interpreter
    env = {**os.environ, "MCP_ENABLED": "false"}
    out = subprocess.check_output(
        [
            sys.executable,
            "-c",
            "from api.main import app; print([getattr(r, 'path', '') for r in app.routes])",
        ],
        env=env,
        cwd=str(ROOT),
        text=True,
    )
    assert "'/mcp'" not in out


def test_tools_and_agent_ledger_http_endpoints_roles_rls_pagination_and_verify(mcp_env: dict[str, Any]) -> None:
    # Seed 3 events in org A and 2 events in another org B
    with owner_session() as db:
        other_org_id, other_user_id = _seed_org_and_user(db, f"other_{uuid.uuid4().hex[:6]}")
        db.commit()

    try:
        exec_a = str(uuid.uuid4())
        for i in range(3):
            agent_ledger.record_event(
                organization_id=mcp_env["org_id"],
                execution_id=exec_a,
                event_type=agent_ledger.EVENT_TOOL_CALL if i < 2 else agent_ledger.EVENT_ERROR,
                service_account_id=mcp_env["sa_full_id"],
                tool_name="query_regulation" if i < 2 else "simulate_network",
                tool_version="1.0.0",
                input_sha256=agent_ledger.sha256_text(f"in-{i}"),
                output_sha256=agent_ledger.sha256_text(f"out-{i}") if i < 2 else None,
                is_error=(i == 2),
                detail={"duration_ms": 10.0 + i},
            )
        agent_ledger.record_event(
            organization_id=other_org_id,
            execution_id=str(uuid.uuid4()),
            event_type=agent_ledger.EVENT_TOOL_CALL,
            user_id=other_user_id,
            tool_name="query_regulation",
            tool_version="1.0.0",
            input_sha256=agent_ledger.sha256_text("other-in"),
            output_sha256=agent_ledger.sha256_text("other-out"),
            is_error=False,
            detail={"duration_ms": 5.0},
        )

        with TestClient(app) as client:
            h_admin = {"Authorization": f"Bearer {mcp_env['admin_token']}"}
            h_ing = {"Authorization": f"Bearer {mcp_env['ing_token']}"}
            h_op = {"Authorization": f"Bearer {mcp_env['op_token']}"}
            h_ger = {"Authorization": f"Bearer {mcp_env['ger_token']}"}

            # /api/v1/tools: admin + ingeniero OK; operador + gerencia 403
            r_list = client.get("/api/v1/tools", headers=h_ing)
            assert r_list.status_code == 200
            assert {t["name"] for t in r_list.json()} == EXPECTED_TOOL_NAMES
            assert client.get("/api/v1/tools", headers=h_admin).status_code == 200
            assert client.get("/api/v1/tools", headers=h_op).status_code == 403
            assert client.get("/api/v1/tools", headers=h_ger).status_code == 403

            # /api/v1/tools/{name}: detail + 404
            r_one = client.get("/api/v1/tools/query_regulation", headers=h_ing)
            assert r_one.status_code == 200
            assert "input_schema" in r_one.json() and "output_schema" in r_one.json()
            assert client.get("/api/v1/tools/does_not_exist", headers=h_ing).status_code == 404

            # /api/v1/agent-ledger: admin ONLY; RLS hides other_org_id; filters & pagination work
            assert client.get("/api/v1/agent-ledger", headers=h_ing).status_code == 403
            assert client.get("/api/v1/agent-ledger", headers=h_op).status_code == 403

            r_page1 = client.get("/api/v1/agent-ledger?limit=2&offset=0", headers=h_admin)
            assert r_page1.status_code == 200
            body1 = r_page1.json()
            assert body1["total"] == 3
            assert len(body1["items"]) == 2
            assert all(ev["execution_id"] == exec_a for ev in body1["items"])

            r_err = client.get(f"/api/v1/agent-ledger?execution_id={exec_a}&is_error=true", headers=h_admin)
            assert r_err.status_code == 200
            assert r_err.json()["total"] == 1
            assert r_err.json()["items"][0]["tool_name"] == "simulate_network"

            # /api/v1/agent-ledger/verify: admin ONLY, verifies strictly caller's organization
            assert client.post("/api/v1/agent-ledger/verify", headers=h_ing).status_code == 403
            r_ver = client.post("/api/v1/agent-ledger/verify", headers=h_admin)
            assert r_ver.status_code == 200
            ver = r_ver.json()
            assert ver["organization_id"] == mcp_env["org_id"]
            assert ver["ok"] is True
            assert ver["rows"] == 3
            assert ver["head_position"] == 3
            assert ver["issues"] == []
    finally:
        delete_organization_logs(other_org_id)
        with owner_session() as db:
            _cleanup_org(db, other_org_id)


def test_mcp_analyze_shutdown_idempotency_and_task_status_with_real_celery(mcp_env: dict[str, Any]) -> None:
    """Two identical analyze_shutdown calls via MCP reuse the same task_id and task_status returns the result."""

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://api:8000",
                headers={"Authorization": f"Bearer {mcp_env['key_full']}", "Host": "api:8000"},
            ) as cli:
                async with Client(streamable_http_client("http://api:8000/mcp/", http_client=cli)) as client:
                    first = await client.call_tool(
                        "analyze_shutdown", {"network_id": mcp_env["net_id"], "pipe_id": "P_MATRIZ_01"}
                    )
                    assert not first.is_error, first
                    d1 = first.structured_content or {}
                    assert d1.get("task_id")

                    second = await client.call_tool(
                        "analyze_shutdown", {"network_id": mcp_env["net_id"], "pipe_id": "P_MATRIZ_01"}
                    )
                    assert not second.is_error, second
                    d2 = second.structured_content or {}
                    assert d2["task_id"] == d1["task_id"]
                    assert d2["reused"] is True

                    # Poll task_status via MCP until Celery finishes
                    deadline = time.monotonic() + 30.0
                    final: dict[str, Any] = {}
                    while time.monotonic() < deadline:
                        poll = await client.call_tool("task_status", {"task_id": d1["task_id"]})
                        assert not poll.is_error, poll
                        final = poll.structured_content or {}
                        if final.get("status") in ("COMPLETED", "FAILED"):
                            break
                        await asyncio.sleep(0.3)
                    assert final.get("status") == "COMPLETED", f"La tarea de cierre no completó en Celery: {final}"
                    assert final.get("summary") is not None

    asyncio.run(_run())
