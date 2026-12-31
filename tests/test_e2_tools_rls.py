# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2b: Sequential and concurrent A/B multi-tenant RLS isolation tests across all 12 tools via MCP."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import text

from api.core.service_accounts import generate_key
from api.core.tool_session import organization_session
from api.main import app
from api.mcp.rate_limit import reset_rate_limit
from api.services import network_registration
from api.services.model_versions import ModelStore
from tests.access_log_util import delete_organization_logs
from tests.owner_db import owner_session
from tests.test_e2_tool_contracts import _cleanup_org, _seed_org_and_user, _seed_signed_document

ROOT = Path(__file__).resolve().parent.parent
MODEL_BYTES = (ROOT / "epanet/modelos/cerete/red_activa.inp").read_bytes()


def _create_service_account(db: Any, *, org_id: int, user_id: int, name: str, scopes: list[str]) -> tuple[int, str]:
    raw_key, sha, prefix = generate_key()
    sa_id = int(
        db.execute(
            text(
                "INSERT INTO service_accounts (organization_id, name, token_sha256, token_prefix, scopes, created_by) "
                "VALUES (:o, :n, :h, :p, :s, :u) RETURNING id"
            ),
            {"o": org_id, "n": name, "h": sha, "p": prefix, "s": scopes, "u": user_id},
        ).scalar_one()
    )
    return sa_id, raw_key


def _seed_tenant(suffix: str) -> dict[str, Any]:
    with owner_session() as db:
        org_id, user_id = _seed_org_and_user(db, suffix)
        sa_id, token = _create_service_account(
            db,
            org_id=org_id,
            user_id=user_id,
            name=f"MCP Tenant {suffix}",
            scopes=["herramientas:leer", "herramientas:calcular"],
        )
        net_code = f"rls_{suffix}"
        net_id = int(
            db.execute(
                text(
                    "INSERT INTO networks (code, name, is_active, is_demo, organization_id) "
                    "VALUES (:c, :c, true, false, :o) RETURNING id"
                ),
                {"c": net_code, "o": org_id},
            ).scalar_one()
        )
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active) "
                "VALUES (:r, 'J1', 'junction', 10, true), (:r, 'J2', 'junction', 10, true)"
            ),
            {"r": net_id},
        )
        db.execute(
            text(
                "INSERT INTO pipes (network_id, id, start_node, end_node, length_m, diameter_mm, roughness, type, is_active) "
                "VALUES (:r, 'P1', 'J1', 'J2', 100, 150, 130, 'pipe', true)"
            ),
            {"r": net_id},
        )
        proj_id = int(
            db.execute(
                text(
                    "INSERT INTO audit_projects "
                    "(name, type, status, target_network_id, file_name, file_path, file_sha256, "
                    "source_crs, detected_crs, diagnosis, network_geojson, organization_id, created_by) "
                    "VALUES (:n, 'ampliacion', 'auditado', :r, 'p.inp', '/tmp/p.inp', :sha, "
                    "'EPSG:4326', true, '{}'::jsonb, '{}'::jsonb, :o, :u) RETURNING id"
                ),
                {"n": f"Proyecto {suffix}", "r": net_id, "sha": "a" * 64, "o": org_id, "u": user_id},
            ).scalar_one()
        )
        run_id = int(
            db.execute(
                text(
                    "INSERT INTO audit_runs (project_id, status, verdict, fingerprint_sha256, pdf_sha256, organization_id, started_at, completed_at) "
                    "VALUES (:p, 'completado', 'APROBADO', :fp, :pdf, :o, NOW(), NOW()) RETURNING id"
                ),
                {"p": proj_id, "fp": uuid.uuid4().hex + uuid.uuid4().hex, "pdf": "b" * 64, "o": org_id},
            ).scalar_one()
        )
        sig_hash = uuid.uuid4().hex + uuid.uuid4().hex
        _seed_signed_document(
            db,
            org_id=org_id,
            user_id=user_id,
            title=f"Dictamen {suffix}",
            sig_hash=sig_hash,
            signer_json='{"nombre": "Ing. Aislado", "profesion": "Ingeniero Civil", "matricula": "99999-CND"}',
            ref_id=run_id,
        )
        task_id = str(uuid.uuid4())
        db.execute(
            text(
                "INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, organization_id) "
                "VALUES (:t, 'cierre', :r, :r, 'COMPLETADO', :o)"
            ),
            {"t": task_id, "r": net_id, "o": org_id},
        )
        db.execute(
            text(
                "INSERT INTO ipuf_balances (network_id, period_start, period_end, "
                "inflow_m3, billed_m3, billed_subscribers, created_by) "
                "VALUES (:r, :ps, :pe, 10000, 7500, 500, :u)"
            ),
            {"r": net_id, "ps": date(2026, 1, 1), "pe": date(2026, 1, 31), "u": user_id},
        )
        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        db.execute(
            text(
                "INSERT INTO telemetry_averages (network_id, node_id, sensor_type, window_start, window_end, mean_value, samples) "
                "VALUES (:r, 'J1', 'presion', :ws, :we, 24.5, 12)"
            ),
            {"r": net_id, "ws": now, "we": now},
        )
        db.commit()

    with organization_session(org_id, user_id=user_id) as db:
        ModelStore(db).promote(net_id, MODEL_BYTES, source="importacion", approved_by=user_id)
        imp = network_registration.create_import(db, MODEL_BYTES, f"{suffix}.inp", user_id)
        import_id = imp["id"]
        db.commit()

    reset_rate_limit(sa_id)
    return {
        "org_id": org_id,
        "user_id": user_id,
        "sa_id": sa_id,
        "token": token,
        "net_id": net_id,
        "proj_id": proj_id,
        "run_id": run_id,
        "sig_hash": sig_hash,
        "task_id": task_id,
        "import_id": import_id,
    }


@pytest.fixture
def two_tenants() -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    a = _seed_tenant(f"a_{uuid.uuid4().hex[:6]}")
    b = _seed_tenant(f"b_{uuid.uuid4().hex[:6]}")
    try:
        yield a, b
    finally:
        reset_rate_limit(a["sa_id"])
        reset_rate_limit(b["sa_id"])
        delete_organization_logs(a["org_id"])
        delete_organization_logs(b["org_id"])
        with owner_session() as db:
            _cleanup_org(db, a["org_id"])
            _cleanup_org(db, b["org_id"])


async def _mcp_call(token: str, tool_name: str, arguments: dict[str, Any]) -> Any:
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app),
        base_url="http://api:8000",
        headers={"Authorization": f"Bearer {token}", "Host": "api:8000"},
    ) as http_client:
        async with Client(streamable_http_client("http://api:8000/mcp/", http_client=http_client)) as client:
            return await client.call_tool(tool_name, arguments)


def test_mcp_rls_sequential_isolation_across_all_12_tools(two_tenants: tuple[dict[str, Any], dict[str, Any]]) -> None:
    tenant_a, tenant_b = two_tenants

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            # Organization A calls every tool targeting Organization B's resources
            cross_calls: list[tuple[str, dict[str, Any]]] = [
                ("simulate_network", {"network_id": tenant_b["net_id"]}),
                ("analyze_shutdown", {"network_id": tenant_b["net_id"], "pipe_id": "P1"}),
                ("compute_confidence_band", {"network_id": tenant_b["net_id"]}),
                ("audit_project", {"project_id": tenant_b["proj_id"], "run_id": tenant_b["run_id"]}),
                ("import_report", {"import_id": tenant_b["import_id"]}),
                ("compare_field_data", {"network_id": tenant_b["net_id"]}),
                ("telemetry_series", {"network_id": tenant_b["net_id"], "node_id": "J1"}),
                ("suggest_field_visits", {"network_id": tenant_b["net_id"]}),
                ("compute_ipuf_balance", {"network_id": tenant_b["net_id"]}),
                ("task_status", {"task_id": tenant_b["task_id"]}),
            ]

            for tool_name, args in cross_calls:
                res = await _mcp_call(tenant_a["token"], tool_name, args)
                if tool_name == "task_status":
                    # task_status never reveals another org's task: either isError or PENDING with no data
                    if not res.is_error:
                        data = res.structured_content or {}
                        assert data.get("status") == "PENDING"
                        assert data.get("summary") is None
                else:
                    assert res.is_error, f"{tool_name} devolvió datos cruzados de la organización B: {res}"

            # verify_signature with B's signature hash: must not reveal B's document or signer
            sig_res = await _mcp_call(tenant_a["token"], "verify_signature", {"fingerprint": tenant_b["sig_hash"]})
            if not sig_res.is_error:
                assert (sig_res.structured_content or {}).get("found") is False

            # query_regulation is global regulatory rules (no tenant data), must succeed for A
            reg_res = await _mcp_call(
                tenant_a["token"],
                "query_regulation",
                {"query": {"query_type": "parameter", "parameter": "presion"}},
            )
            assert not reg_res.is_error

    asyncio.run(_run())


def test_mcp_rls_concurrent_mixed_calls_never_leak_between_orgs(
    two_tenants: tuple[dict[str, Any], dict[str, Any]],
) -> None:
    tenant_a, tenant_b = two_tenants

    async def _run() -> None:
        async with app.router.lifespan_context(app):
            tasks = []
            expected: list[tuple[str, int, bool]] = []
            for idx in range(16):
                if idx % 4 == 0:
                    # A reading its own IPUF balance -> must succeed with A's network_id
                    tasks.append(
                        _mcp_call(tenant_a["token"], "compute_ipuf_balance", {"network_id": tenant_a["net_id"]})
                    )
                    expected.append(("A_own", tenant_a["net_id"], False))
                elif idx % 4 == 1:
                    # B reading its own IPUF balance -> must succeed with B's network_id
                    tasks.append(
                        _mcp_call(tenant_b["token"], "compute_ipuf_balance", {"network_id": tenant_b["net_id"]})
                    )
                    expected.append(("B_own", tenant_b["net_id"], False))
                elif idx % 4 == 2:
                    # A trying to read B's network -> must fail
                    tasks.append(
                        _mcp_call(tenant_a["token"], "compute_ipuf_balance", {"network_id": tenant_b["net_id"]})
                    )
                    expected.append(("A_cross", tenant_b["net_id"], True))
                else:
                    # B trying to read A's network -> must fail
                    tasks.append(
                        _mcp_call(tenant_b["token"], "compute_ipuf_balance", {"network_id": tenant_a["net_id"]})
                    )
                    expected.append(("B_cross", tenant_a["net_id"], True))

            results = await asyncio.gather(*tasks)
            for (label, target_net, should_error), res in zip(expected, results, strict=True):
                if should_error:
                    assert res.is_error, f"Fuga concurrente en {label}: {res}"
                else:
                    assert not res.is_error, f"Fallo inesperado en {label}: {res}"
                    assert (res.structured_content or {}).get("network_id") == target_net

    asyncio.run(_run())
