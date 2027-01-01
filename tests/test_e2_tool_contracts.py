# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2a: contract, golden schema, scope, size ceiling, provenance, idempotency and A/B isolation tests."""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ConfigDict
from sqlalchemy import text

from api.core import rls
from api.core.database import system_session
from api.services import agent_ledger
from api.services.analytics.ipuf_balance import PENDING_FORMULA_MESSAGE
from api.services.tools import (
    EXPECTED_TOOL_NAMES,
    LaunchedTaskOutput,
    ToolDefinition,
    ToolError,
    ToolInput,
    ToolOutput,
    ToolRegistry,
    registry,
)
from api.services.tools.provenance import SQL_ENGINE_VERSION, build_provenance
from tests.owner_db import owner_session

GOLDEN_DIR = Path(__file__).resolve().parent / "golden" / "tools"
ALL_SCOPES = ("herramientas:leer", "herramientas:calcular")
READ_ONLY_SCOPES = ("herramientas:leer",)
NET3_PATH = Path(__file__).resolve().parent / "corpus" / "descargas" / "net3.inp"


def _seed_org_and_user(db: Any, suffix: str) -> tuple[int, int]:
    org_id = int(
        db.execute(
            text("INSERT INTO organizations (code, name) VALUES (:c, :n) RETURNING id"),
            {"c": f"e2c_{suffix}", "n": f"Org E2 Contrato {suffix}"},
        ).scalar_one()
    )
    user_id = int(
        db.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id)
            VALUES (:u, :e, 'x', 'Usuario Prueba', (SELECT id FROM roles WHERE name = 'ingeniero'), true, :o)
            RETURNING id
        """),
            {"u": f"e2c_u_{suffix}", "e": f"e2c_{suffix}@ejemplo.invalid", "o": org_id},
        ).scalar_one()
    )
    return org_id, user_id


def _seed_signed_document(
    db: Any,
    *,
    org_id: int,
    user_id: int,
    title: str,
    sig_hash: str,
    signer_json: str,
    ref_id: int = 1,
) -> None:
    prof_id = db.execute(
        text("SELECT id FROM professional_profiles WHERE user_id = :u LIMIT 1"),
        {"u": user_id},
    ).scalar()
    if prof_id is None:
        prof_id = int(
            db.execute(
                text("""
                INSERT INTO professional_profiles (
                    user_id, full_name, profession, license_number, license_issued_on,
                    consented_at, purpose_version, status, organization_id
                )
                VALUES (:u, 'Ingeniero Prueba', 'Ingeniero Civil', :lic, '2020-01-15',
                        NOW(), 'v1', 'pendiente_validacion', :o)
                RETURNING id
            """),
                {"u": user_id, "lic": f"MP-{user_id}", "o": org_id},
            ).scalar_one()
        )
    ch = agent_ledger.sha256_text(f"ch_{sig_hash}")
    db.execute(
        text("""
        INSERT INTO signed_documents (
            type, reference_id, title, content_hash, render_data,
            base_pdf_path, base_pdf_sha256, status, signed_at,
            signer_id, profile_id, signer, statement, signature_type,
            signature_hash, signed_pdf_path, signed_pdf_sha256, organization_id
        )
        VALUES (
            'reporte_regulatorio', :ref, :title, :ch, '{}'::jsonb,
            'obj:base.pdf', :ch, 'firmado', NOW(),
            :u, :pid, CAST(:signer AS JSONB), 'Declaración de prueba', 'electronica',
            :sh, 'obj:signed.pdf', :ch, :o
        )
    """),
        {
            "ref": ref_id,
            "title": title,
            "ch": ch,
            "u": user_id,
            "pid": prof_id,
            "signer": signer_json,
            "sh": sig_hash,
            "o": org_id,
        },
    )


def _cleanup_org(db: Any, org_id: int) -> None:
    db.execute(text("SET LOCAL session_replication_role = replica"))
    db.execute(text("DELETE FROM agent_ledger WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM agent_ledger_heads WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM signed_documents WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM professional_profiles WHERE organization_id = :o"), {"o": org_id})
    db.execute(
        text("DELETE FROM audit_findings WHERE run_id IN (SELECT id FROM audit_runs WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(text("DELETE FROM audit_runs WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM audit_projects WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM network_imports WHERE organization_id = :o"), {"o": org_id})
    db.execute(
        text("DELETE FROM ipuf_balances WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(
        text("DELETE FROM telemetry_averages WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(
        text("DELETE FROM async_tasks WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(
        text("DELETE FROM node_confidence WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(
        text("DELETE FROM pipes WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(
        text("DELETE FROM nodes WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(text("UPDATE networks SET model_version_id = NULL WHERE organization_id = :o"), {"o": org_id})
    db.execute(
        text("DELETE FROM model_versions WHERE network_id IN (SELECT id FROM networks WHERE organization_id = :o)"),
        {"o": org_id},
    )
    db.execute(text("DELETE FROM networks WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM service_accounts WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM users WHERE organization_id = :o"), {"o": org_id})
    db.execute(text("DELETE FROM organizations WHERE id = :o"), {"o": org_id})
    db.execute(text("SET LOCAL session_replication_role = origin"))


# ─── Golden schemas & contract invariants ───────────────────────────────────


def test_registry_has_exact_twelve_tools():
    tools = registry.all()
    assert {t.name for t in tools} == EXPECTED_TOOL_NAMES
    assert len(tools) == 12
    assert [t.name for t in tools] == sorted(EXPECTED_TOOL_NAMES)
    assert len(registry.catalog()) == 12


@pytest.mark.parametrize("tool_name", sorted(EXPECTED_TOOL_NAMES))
def test_golden_schema_matches_definition(tool_name: str):
    tool = registry.get(tool_name)
    golden_file = GOLDEN_DIR / f"{tool_name}.json"
    assert golden_file.is_file(), f"Falta esquema dorado: {golden_file}"
    expected = json.loads(golden_file.read_text(encoding="utf-8"))
    actual = tool.schemas_snapshot()
    assert actual == expected, (
        f"El contrato de '{tool_name}' cambió respecto a {golden_file.name}; "
        "si el cambio es intencional, suba la versión semver y regenere el esquema dorado."
    )


def test_definition_invariants_reject_invalid_contracts():
    class GoodIn(ToolInput):
        x: int

    class LooseIn(ToolInput):
        model_config = ConfigDict(extra="allow")
        x: int

    class GoodOut(ToolOutput):
        value: int

    def _noop(inp: Any, org_id: int) -> ToolOutput:
        return GoodOut(
            value=1,
            provenance=build_provenance(
                tool_name="demo_tool",
                tool_version="1.0.0",
                classification="importado",
                engine_version=SQL_ENGINE_VERSION,
            ),
        )

    # Non-forbid input
    with pytest.raises(ValueError, match="extra='forbid'"):
        ToolDefinition(
            name="demo_tool",
            title="Demo",
            description="Demo",
            version="1.0.0",
            input_model=LooseIn,  # type: ignore[arg-type]
            output_model=GoodOut,
            scope="herramientas:leer",
            level="A0",
            mode="sincrona",
            read_only=True,
            requires_approval=False,
            execute=_noop,
        )

    # A2 without approval
    with pytest.raises(ValueError, match="requires_approval=True"):
        ToolDefinition(
            name="demo_tool",
            title="Demo",
            description="Demo",
            version="1.0.0",
            input_model=GoodIn,
            output_model=GoodOut,
            scope="herramientas:calcular",
            level="A2",
            mode="sincrona",
            read_only=True,
            requires_approval=False,
            execute=_noop,
        )

    # read_only=False without approval
    with pytest.raises(ValueError, match="requires_approval=True"):
        ToolDefinition(
            name="demo_tool",
            title="Demo",
            description="Demo",
            version="1.0.0",
            input_model=GoodIn,
            output_model=GoodOut,
            scope="herramientas:calcular",
            level="A1",
            mode="sincrona",
            read_only=False,
            requires_approval=False,
            execute=_noop,
        )

    # mode='tarea' without celery_task
    with pytest.raises(ValueError, match="celery_task"):
        ToolDefinition(
            name="demo_tool",
            title="Demo",
            description="Demo",
            version="1.0.0",
            input_model=GoodIn,
            output_model=LaunchedTaskOutput,
            scope="herramientas:calcular",
            level="A1",
            mode="tarea",
            read_only=True,
            requires_approval=False,
            execute=_noop,
        )

    # herramientas:leer cannot be A2
    with pytest.raises(ValueError, match="herramientas:leer"):
        ToolDefinition(
            name="demo_tool",
            title="Demo",
            description="Demo",
            version="1.0.0",
            input_model=GoodIn,
            output_model=GoodOut,
            scope="herramientas:leer",
            level="A2",
            mode="sincrona",
            read_only=True,
            requires_approval=True,
            execute=_noop,
        )


# ─── Argument bounds, extra fields, scope denial & 64 KB ceiling ────────────


def test_extra_arguments_and_bounds_are_rejected_and_logged():
    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_id, user_id = _seed_org_and_user(db, suffix)
        db.commit()

    try:
        # Extra field rejected
        with pytest.raises(ToolError) as exc_info:
            registry.invoke(
                "compare_field_data",
                {"network_id": 1, "unexpected": True},
                organization_id=org_id,
                granted_scopes=ALL_SCOPES,
                user_id=user_id,
            )
        assert exc_info.value.code == "invalid_arguments"

        # Huge integer (> INT4) rejected cleanly, never DB 500
        with pytest.raises(ToolError) as exc_info:
            registry.invoke(
                "compare_field_data",
                {"network_id": 10**20},
                organization_id=org_id,
                granted_scopes=ALL_SCOPES,
                user_id=user_id,
            )
        assert exc_info.value.code == "invalid_arguments"

        # Out-of-range duration & hour > duration_hours
        for bad_args in (
            {"network_id": 1, "hour": 12, "duration_hours": 500},
            {"network_id": 1, "hour": 30, "duration_hours": 24},
        ):
            with pytest.raises(ToolError) as exc_info:
                registry.invoke(
                    "simulate_network",
                    bad_args,
                    organization_id=org_id,
                    granted_scopes=ALL_SCOPES,
                    user_id=user_id,
                )
            assert exc_info.value.code == "invalid_arguments"

        # Insufficient scope denied AND logged as error in agent_ledger
        with pytest.raises(ToolError) as exc_info:
            registry.invoke(
                "simulate_network",
                {"network_id": 1, "hour": 12, "duration_hours": 24},
                organization_id=org_id,
                granted_scopes=READ_ONLY_SCOPES,
                user_id=user_id,
            )
        assert exc_info.value.code == "insufficient_scope"

        with system_session() as db:
            rows = (
                db.execute(
                    text(
                        "SELECT event_type, is_error, detail FROM agent_ledger WHERE organization_id = :o ORDER BY chain_position"
                    ),
                    {"o": org_id},
                )
                .mappings()
                .all()
            )
        assert len(rows) == 5
        assert all(r["event_type"] == "error" and r["is_error"] is True for r in rows)
        assert rows[-1]["detail"]["error_code"] == "insufficient_scope"
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_id)
            db.commit()


def test_output_size_ceiling_blocks_payload_over_64kb():
    class BigIn(ToolInput):
        size: int

    class BigOut(ToolOutput):
        blob: str

    def _big(inp: BigIn, org_id: int) -> BigOut:
        return BigOut(
            blob="A" * inp.size,
            provenance=build_provenance(
                tool_name="big_output_tool",
                tool_version="1.0.0",
                classification="importado",
                engine_version=SQL_ENGINE_VERSION,
            ),
        )

    local_reg = ToolRegistry()
    local_reg.register(
        ToolDefinition(
            name="big_output_tool",
            title="Prueba de tope",
            description="Herramienta sintética para probar el límite de 64 KB.",
            version="1.0.0",
            input_model=BigIn,
            output_model=BigOut,
            scope="herramientas:leer",
            level="A0",
            mode="sincrona",
            read_only=True,
            requires_approval=False,
            execute=_big,
        )
    )

    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_id, user_id = _seed_org_and_user(db, suffix)
        db.commit()
    try:
        with pytest.raises(ToolError) as exc_info:
            local_reg.invoke(
                "big_output_tool",
                {"size": 70_000},
                organization_id=org_id,
                granted_scopes=READ_ONLY_SCOPES,
                user_id=user_id,
            )
        assert exc_info.value.code == "output_too_large"
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_id)
            db.commit()


# ─── Seeded telemetry & demo network provenance + IPUF pending formula ──────


def test_seeded_telemetry_and_demo_network_are_labeled_in_provenance():
    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_id, user_id = _seed_org_and_user(db, suffix)
        net_id = int(
            db.execute(
                text("""
                INSERT INTO networks (code, name, is_active, is_demo, organization_id)
                VALUES (:c, :n, true, true, :o) RETURNING id
            """),
                {"c": f"e2demo_{suffix}", "n": f"Red Demo {suffix}", "o": org_id},
            ).scalar_one()
        )
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active) VALUES (:r, 'N1', 'junction', 10, true)"
            ),
            {"r": net_id},
        )
        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        db.execute(
            text("""
            INSERT INTO telemetry_averages (network_id, node_id, sensor_type, window_start, window_end,
                                            mean_value, min_value, max_value, samples)
            VALUES (:r, 'N1', 'presion', :ws, :we, 25.4, 24.0, 26.0, -1)
        """),
            {"r": net_id, "ws": now - timedelta(hours=2), "we": now - timedelta(hours=1)},
        )
        db.execute(
            text("""
            INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                                       billed_m3, billed_subscribers, created_by)
            VALUES (:r, :ps, :pe, 10000.0, 'macromedicion', 7500.0, 500, :u)
        """),
            {"r": net_id, "ps": date(2026, 1, 1), "pe": date(2026, 1, 31), "u": user_id},
        )
        db.commit()

    try:
        tel_out = registry.invoke(
            "telemetry_series",
            {"network_id": net_id, "measurement_type": "presion", "days": 7, "node_id": "N1"},
            organization_id=org_id,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_id,
        )
        assert tel_out.provenance.is_demo_network is True
        assert tel_out.provenance.contains_seeded_telemetry is True
        assert tel_out.provenance.classification == "estimado"
        assert tel_out.provenance.note and "samples = -1" in tel_out.provenance.note

        ipuf_out = registry.invoke(
            "compute_ipuf_balance",
            {"network_id": net_id},
            organization_id=org_id,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_id,
        )
        assert ipuf_out.provenance.is_demo_network is True
        assert ipuf_out.ipuf is None
        assert ipuf_out.formula_message == PENDING_FORMULA_MESSAGE
        balances = ipuf_out.balances
        assert len(balances) == 1
        assert balances[0].ipuf is None
        assert balances[0].message == PENDING_FORMULA_MESSAGE
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_id)
            db.commit()


# ─── Net3 simulation + idempotency of analyze_shutdown ──────────────────────


def _poll_until_done(task_id: str, org_id: int, user_id: int, timeout_s: float = 45.0) -> Any:
    deadline = time.monotonic() + timeout_s
    last = None
    while time.monotonic() < deadline:
        last = registry.invoke(
            "task_status",
            {"task_id": task_id},
            organization_id=org_id,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_id,
        )
        if last.status in ("COMPLETED", "FAILED"):
            return last
        time.sleep(0.3)
    return last


def test_simulate_network_on_net3_and_analyze_shutdown_idempotency(admin_token):
    with system_session() as db:
        row = (
            db.execute(
                text("""
            SELECT n.id, n.organization_id, p.id AS pipe_id,
                   (SELECT id FROM users WHERE organization_id = n.organization_id ORDER BY id LIMIT 1) AS uid
              FROM networks n
              JOIN pipes p ON p.network_id = n.id AND p.is_active AND COALESCE(p.type, 'pipe') = 'pipe'
             WHERE n.is_active
             ORDER BY n.id, p.id
             LIMIT 1
        """)
            )
            .mappings()
            .first()
        )
    assert row is not None
    net_id, org_id, pipe_id, user_id = int(row["id"]), int(row["organization_id"]), str(row["pipe_id"]), int(row["uid"])

    # 1. Idempotency: calling analyze_shutdown twice returns the SAME task_id and reused=True
    first = registry.invoke(
        "analyze_shutdown",
        {"network_id": net_id, "pipe_id": pipe_id},
        organization_id=org_id,
        granted_scopes=ALL_SCOPES,
        user_id=user_id,
    )
    second = registry.invoke(
        "analyze_shutdown",
        {"network_id": net_id, "pipe_id": pipe_id},
        organization_id=org_id,
        granted_scopes=ALL_SCOPES,
        user_id=user_id,
    )
    assert first.task_id == second.task_id
    assert second.reused is True
    assert first.provenance.classification == "simulado"
    assert first.provenance.model_sha256 is not None

    # Wait for shutdown task to complete and check typed summary via task_status
    done_shutdown = _poll_until_done(first.task_id, org_id, user_id)
    assert done_shutdown is not None
    assert done_shutdown.status == "COMPLETED", done_shutdown.error
    assert done_shutdown.summary.kind == "analyze_shutdown"

    # 2. simulate_network on Net3 (pumps + tanks) via real Celery worker
    if NET3_PATH.is_file():
        from api.services.model_versions import ModelStore

        suffix = uuid.uuid4().hex[:8]
        with owner_session() as db:
            net3_org, net3_user = _seed_org_and_user(db, f"n3_{suffix}")
            net3_id = int(
                db.execute(
                    text(
                        "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :n, true, :o) RETURNING id"
                    ),
                    {"c": f"net3_{suffix}", "n": f"Net3 {suffix}", "o": net3_org},
                ).scalar_one()
            )
            db.commit()
        try:
            with rls.context(rls.for_organization(net3_org)), owner_session() as db:
                ModelStore(db).promote(net3_id, NET3_PATH.read_bytes(), source="importacion", approved_by=net3_user)
                db.commit()

            sim_launch = registry.invoke(
                "simulate_network",
                {"network_id": net3_id, "hour": 12, "duration_hours": 24, "min_pressure_mwc": 15.0},
                organization_id=net3_org,
                granted_scopes=ALL_SCOPES,
                user_id=net3_user,
            )
            sim_done = _poll_until_done(sim_launch.task_id, net3_org, net3_user)
            assert sim_done is not None
            assert sim_done.status == "COMPLETED", sim_done.error
            summary = sim_done.summary
            assert summary.kind == "simulate_network"
            assert summary.total_nodes >= 90
            assert len(summary.worst_nodes) == 10
            assert summary.min_pressure_mwc is not None
        finally:
            with owner_session() as db:
                _cleanup_org(db, net3_org)
                db.commit()


# ─── Cross-organization A/B isolation across all 12 tools ───────────────────


def test_ab_isolation_across_all_twelve_tools():
    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_a, user_a = _seed_org_and_user(db, f"a_{suffix}")
        org_b, user_b = _seed_org_and_user(db, f"b_{suffix}")

        net_b = int(
            db.execute(
                text(
                    "INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :n, true, :o) RETURNING id"
                ),
                {"c": f"netb_{suffix}", "n": f"Red Secreta B {suffix}", "o": org_b},
            ).scalar_one()
        )
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active) VALUES (:r, 'NB-1', 'junction', 10, true)"
            ),
            {"r": net_b},
        )
        db.execute(
            text("""
            INSERT INTO pipes (network_id, id, start_node, end_node, length_m, diameter_mm, roughness, type, is_active)
            VALUES (:r, 'PB-1', 'NB-1', 'NB-1', 100, 100, 130, 'pipe', true)
        """),
            {"r": net_b},
        )
        proj_b = int(
            db.execute(
                text("""
                INSERT INTO audit_projects (name, type, file_name, file_sha256, file_path, source_crs,
                                            detected_crs, diagnosis, network_geojson,
                                            organization_id, created_by, target_network_id)
                VALUES ('Proyecto B', 'ampliacion', 'b.inp', :sha, 'obj:b.inp', 'EPSG:4326',
                        false, '{}'::jsonb, '{}'::jsonb, :o, :u, :r) RETURNING id
            """),
                {"sha": agent_ledger.sha256_text(f"pb_{suffix}"), "o": org_b, "u": user_b, "r": net_b},
            ).scalar_one()
        )
        imp_b = str(
            db.execute(
                text("""
                INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, organization_id)
                VALUES (:u, 'secreto_b.inp', :sha, :c, '{}'::jsonb, 'pendiente', :o) RETURNING id
            """),
                {"u": user_b, "sha": agent_ledger.sha256_text(f"imp_{suffix}"), "c": b"; B\n", "o": org_b},
            ).scalar_one()
        )
        task_b = str(uuid.uuid4())
        db.execute(
            text("""
            INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, task_name, result)
            VALUES (:tid, 'cierre', :r, :r, 'COMPLETED', 'api.tasks.scenarios.analyze_shutdown',
                    '{"tuberia_id": "PB-1", "resumen": {"afectados": 99}}'::jsonb)
        """),
            {"tid": task_b, "r": net_b},
        )
        sig_hash_b = agent_ledger.sha256_text(f"sig_{suffix}")
        _seed_signed_document(
            db,
            org_id=org_b,
            user_id=user_b,
            title="Secreto B",
            sig_hash=sig_hash_b,
            signer_json='{"nombre":"Ing B","profesion":"Ingeniero Civil","matricula":"12345"}',
        )
        db.commit()

    try:
        # Tools taking network_id/project_id/import_id must reject B's resources for org A
        for tool_name, args in (
            ("simulate_network", {"network_id": net_b, "hour": 12, "duration_hours": 24}),
            ("analyze_shutdown", {"network_id": net_b, "pipe_id": "PB-1"}),
            ("compute_confidence_band", {"network_id": net_b, "samples": 10}),
            ("audit_project", {"project_id": proj_b}),
            ("import_report", {"import_id": imp_b}),
            ("compare_field_data", {"network_id": net_b}),
            ("telemetry_series", {"network_id": net_b, "measurement_type": "presion", "days": 7}),
            ("suggest_field_visits", {"network_id": net_b, "limit": 5}),
            ("compute_ipuf_balance", {"network_id": net_b}),
        ):
            with pytest.raises(ToolError) as exc_info:
                registry.invoke(
                    tool_name,
                    args,
                    organization_id=org_a,
                    granted_scopes=ALL_SCOPES,
                    user_id=user_a,
                )
            assert exc_info.value.code == "not_found", f"{tool_name} no aisló recurso de B"

        # task_status: org A sees PENDING and no summary for B's COMPLETED task
        ts_out = registry.invoke(
            "task_status",
            {"task_id": task_b},
            organization_id=org_a,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_a,
        )
        assert ts_out.status == "PENDING"
        assert ts_out.summary is None

        # verify_signature: org A sees found=False for B's signed document
        vs_out = registry.invoke(
            "verify_signature",
            {"fingerprint": sig_hash_b},
            organization_id=org_a,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_a,
        )
        assert vs_out.found is False
        assert vs_out.is_valid is False

        # query_regulation: global rules, returns only rule metadata (never B's org data)
        qr_out = registry.invoke(
            "query_regulation",
            {"query": {"query_type": "parameter", "parameter": "presion", "population": 20000, "scenario": "qmh"}},
            organization_id=org_a,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_a,
        )
        assert qr_out.provenance.rules_version is not None
        assert "Secreto B" not in json.dumps(qr_out.model_dump(mode="json"))

        # agent_ledger RLS: org A sees none of org B's ledger rows
        agent_ledger.record_event(
            organization_id=org_b,
            execution_id=uuid.uuid4(),
            event_type="pregunta",
            user_id=user_b,
            question_sha256=agent_ledger.sha256_text("pregunta secreta B"),
        )
        with rls.context(rls.for_organization(org_a)):
            from api.core.database import SessionLocal

            with SessionLocal() as db:
                b_visible = db.execute(
                    text("SELECT COUNT(*) FROM agent_ledger WHERE organization_id = :b"),
                    {"b": org_b},
                ).scalar_one()
        assert b_visible == 0
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_a)
            _cleanup_org(db, org_b)
            db.commit()


def test_suggest_field_visits_without_confidence_levels():
    """E2c: a node that only comes from a shutdown has no level; it used to end in an internal error."""
    suffix = f"nv_{uuid.uuid4().hex[:6]}"
    with owner_session() as db:
        org_id, user_id = _seed_org_and_user(db, suffix)
        net_id = db.execute(
            text(
                "INSERT INTO networks (code, name, is_active, is_demo, organization_id) "
                "VALUES (:c, :c, true, false, :o) RETURNING id"
            ),
            {"c": f"e2c_{suffix}", "o": org_id},
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO nodes (network_id, id, type, elevation, is_active) VALUES (:r, 'J-1', 'junction', 10, true)"
            ),
            {"r": net_id},
        )
        result = {"estado": "completado", "tuberia_id": "P-1", "nodos": [{"id": "J-1", "estado": "sin_servicio"}]}
        db.execute(
            text(
                "INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result, organization_id) "
                "VALUES (:t, 'cierre', :r, :r, 'COMPLETED', CAST(:j AS jsonb), :o)"
            ),
            {"t": str(uuid.uuid4()), "r": net_id, "j": json.dumps(result), "o": org_id},
        )
    try:
        output = registry.invoke(
            "suggest_field_visits",
            {"network_id": net_id},
            organization_id=org_id,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_id,
        )
        assert [(s.node_id, s.level) for s in output.suggestions] == [("J-1", None)]
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_id)
