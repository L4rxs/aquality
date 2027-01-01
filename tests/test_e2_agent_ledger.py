# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E2a: chained agent ledger (REG) concurrency, immutability, RLS, tamper detection, anchor,
fail-closed behavior and migration 0030 round-trip tests.
"""

from __future__ import annotations

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from alembic import command
from api.core import rls
from api.core.connection import build_engine
from api.core.database import SessionLocal, engine, system_session
from api.services import agent_ledger
from api.services.tools import registry
from scripts import migrations as mig
from scripts import verify_agent_ledger
from tests.owner_db import OWNER_URL, owner_session
from tests.test_e2_tool_contracts import READ_ONLY_SCOPES, _cleanup_org, _seed_org_and_user
from tests.test_f09_alembic import temporary_database  # noqa: F401


@pytest.fixture
def isolated_orgs():
    suffix = uuid.uuid4().hex[:8]
    with owner_session() as db:
        org_a, user_a = _seed_org_and_user(db, f"reg_a_{suffix}")
        org_b, user_b = _seed_org_and_user(db, f"reg_b_{suffix}")
        db.commit()
    try:
        yield (org_a, user_a, org_b, user_b)
    finally:
        with owner_session() as db:
            _cleanup_org(db, org_a)
            _cleanup_org(db, org_b)
            db.commit()


def test_concurrent_inserts_two_orgs_no_gaps_and_server_controls_fields(isolated_orgs):
    org_a, user_a, org_b, user_b = isolated_orgs
    per_thread = 12
    threads_per_org = 4

    def _worker(org_id: int, user_id: int, idx: int) -> list[int]:
        positions: list[int] = []
        for i in range(per_thread):
            res = agent_ledger.record_event(
                organization_id=org_id,
                execution_id=uuid.uuid4(),
                event_type=agent_ledger.EVENT_TOOL_CALL,
                user_id=user_id,
                tool_name="query_regulation",
                tool_version="1.0.0",
                idempotency_key=agent_ledger.sha256_text(f"{org_id}:{idx}:{i}"),
                input_sha256=agent_ledger.sha256_text(f"in:{org_id}:{idx}:{i}"),
                output_sha256=agent_ledger.sha256_text(f"out:{org_id}:{idx}:{i}"),
                detail={"worker": idx, "iter": i},
            )
            positions.append(res["chain_position"])
        return positions

    with ThreadPoolExecutor(max_workers=threads_per_org * 2) as pool:
        futs_a = [pool.submit(_worker, org_a, user_a, i) for i in range(threads_per_org)]
        futs_b = [pool.submit(_worker, org_b, user_b, i) for i in range(threads_per_org)]
        pos_a = sorted(p for f in futs_a for p in f.result())
        pos_b = sorted(p for f in futs_b for p in f.result())

    expected = list(range(1, per_thread * threads_per_org + 1))
    assert pos_a == expected
    assert pos_b == expected

    # Client cannot impose chain_position or fingerprints on INSERT
    with rls.context(rls.for_organization(org_a, user_id=user_a)), SessionLocal() as db:
        row = (
            db.execute(
                text("""
                INSERT INTO agent_ledger (
                    organization_id, chain_position, execution_id, event_type, user_id,
                    created_at, previous_fingerprint, row_fingerprint
                )
                VALUES (
                    :o, 999999, CAST(:e AS uuid), 'pregunta', :u,
                    '2000-01-01T00:00:00Z'::timestamptz, :fake, :fake
                )
                RETURNING chain_position, previous_fingerprint, row_fingerprint, created_at
            """),
                {"o": org_a, "e": str(uuid.uuid4()), "u": user_a, "fake": "f" * 64},
            )
            .mappings()
            .one()
        )
        db.commit()
    assert int(row["chain_position"]) == len(expected) + 1
    assert row["previous_fingerprint"] != "f" * 64
    assert row["row_fingerprint"] != "f" * 64
    assert row["created_at"].year >= 2026

    # Verify both chains end-to-end (Python + DB hash + heads)
    with system_session() as db:
        report_a = agent_ledger.verify(db, organization_id=org_a)
        report_b = agent_ledger.verify(db, organization_id=org_b)
    assert report_a.ok, report_a.issues
    assert report_b.ok, report_b.issues
    assert report_a.total_rows == len(expected) + 1
    assert report_b.total_rows == len(expected)


def test_immutability_and_rls_for_app_roles_and_owner(isolated_orgs):
    org_a, user_a, org_b, _user_b = isolated_orgs
    rec = agent_ledger.record_event(
        organization_id=org_a,
        execution_id=uuid.uuid4(),
        event_type=agent_ledger.EVENT_QUESTION,
        user_id=user_a,
        question_sha256=agent_ledger.question_fingerprint(b"k" * 32, uuid.uuid4(), "¿Cuál es la presión mínima?"),
    )
    row_id = rec["id"]

    # Re-run prepare_rls twice to guarantee permissions survive every startup
    assert mig.prepare_rls(OWNER_URL) is True
    assert mig.prepare_rls(OWNER_URL) is True

    bare = build_engine(engine.url.render_as_string(hide_password=False), poolclass=NullPool)
    try:
        # Both aquality_rls and aquality_system are denied UPDATE/DELETE/TRUNCATE on agent_ledger
        # and ALL operations on agent_ledger_heads
        for role in ("aquality_rls", "aquality_system"):
            for sql in (
                f"UPDATE agent_ledger SET is_error = true WHERE id = {row_id}",
                f"DELETE FROM agent_ledger WHERE id = {row_id}",
                "TRUNCATE agent_ledger",
                "SELECT * FROM agent_ledger_heads",
                "DELETE FROM agent_ledger_heads",
                "TRUNCATE agent_ledger_heads",
            ):
                with bare.connect() as conn:
                    conn.execute(text(f"SET ROLE {role}"))
                    conn.execute(text("SELECT set_config('app.org_id', :o, false)"), {"o": str(org_a)})
                    with pytest.raises(DBAPIError, match="permission denied"):
                        conn.execute(text(sql))
                    conn.rollback()

        # RLS: org A cannot insert a row belonging to org B (42501)
        with rls.context(rls.for_organization(org_a, user_id=user_a)), SessionLocal() as db:
            with pytest.raises(DBAPIError, match="row-level security"):
                db.execute(
                    text("""
                    INSERT INTO agent_ledger (organization_id, execution_id, event_type, user_id)
                    VALUES (:b, CAST(:e AS uuid), 'pregunta', :u)
                """),
                    {"b": org_b, "e": str(uuid.uuid4()), "u": user_a},
                )
            db.rollback()

        # Closed context sees 0 rows
        with rls.context(rls.CLOSED), SessionLocal() as db:
            assert db.execute(text("SELECT COUNT(*) FROM agent_ledger")).scalar_one() == 0
    finally:
        bare.dispose()

    # Owner is ALSO blocked by immutability triggers (23514 check_violation)
    for sql in (
        f"UPDATE agent_ledger SET is_error = true WHERE id = {row_id}",
        f"DELETE FROM agent_ledger WHERE id = {row_id}",
        "TRUNCATE agent_ledger",
        f"DELETE FROM agent_ledger_heads WHERE organization_id = {org_a}",
        "TRUNCATE agent_ledger_heads",
    ):
        with owner_session() as db:
            with pytest.raises(DBAPIError, match="inmutable"):
                db.execute(text(sql))
            db.rollback()


def test_approval_check_constraint_requires_reauthentication(isolated_orgs):
    org_a, user_a, _, _ = isolated_orgs

    with pytest.raises(agent_ledger.AgentLedgerWriteError):
        agent_ledger.record_event(
            organization_id=org_a,
            execution_id=uuid.uuid4(),
            event_type=agent_ledger.EVENT_APPROVAL,
            user_id=user_a,
            approval={"decision": "aprobado", "reautenticado": False},
        )

    ok = agent_ledger.record_event(
        organization_id=org_a,
        execution_id=uuid.uuid4(),
        event_type=agent_ledger.EVENT_APPROVAL,
        user_id=user_a,
        approval={"decision": "aprobado", "reautenticado": True},
    )
    assert ok["chain_position"] == 1


def test_tamper_deletion_gap_and_external_anchor_detection(isolated_orgs, tmp_path: Path):
    org_a, user_a, org_b, user_b = isolated_orgs
    for i in range(4):
        agent_ledger.record_event(
            organization_id=org_a,
            execution_id=uuid.uuid4(),
            event_type=agent_ledger.EVENT_QUESTION,
            user_id=user_a,
            question_sha256=agent_ledger.sha256_text(f"qa-{i}"),
        )
        agent_ledger.record_event(
            organization_id=org_b,
            execution_id=uuid.uuid4(),
            event_type=agent_ledger.EVENT_QUESTION,
            user_id=user_b,
            question_sha256=agent_ledger.sha256_text(f"qb-{i}"),
        )

    anchor_path = tmp_path / "anchor.json"
    assert verify_agent_ledger.main(["--organization-id", str(org_a), "--save-anchor", str(anchor_path)]) == 0
    assert anchor_path.is_file()

    # 1. Superuser alters row 2 of org A -> detected (exit code 1)
    with owner_session() as db:
        db.execute(text("SET LOCAL session_replication_role = replica"))
        db.execute(
            text("UPDATE agent_ledger SET is_error = true WHERE organization_id = :o AND chain_position = 2"),
            {"o": org_a},
        )
        db.commit()
    assert verify_agent_ledger.main(["--organization-id", str(org_a)]) == 1

    # Restore row 2
    with owner_session() as db:
        db.execute(text("SET LOCAL session_replication_role = replica"))
        db.execute(
            text("UPDATE agent_ledger SET is_error = false WHERE organization_id = :o AND chain_position = 2"),
            {"o": org_a},
        )
        db.commit()
    assert verify_agent_ledger.main(["--organization-id", str(org_a)]) == 0

    # 2. Superuser deletes row 2 of org B -> gap + broken link detected
    with owner_session() as db:
        db.execute(text("SET LOCAL session_replication_role = replica"))
        db.execute(
            text("DELETE FROM agent_ledger WHERE organization_id = :o AND chain_position = 2"),
            {"o": org_b},
        )
        db.commit()
    with system_session() as db:
        rep_b = agent_ledger.verify(db, organization_id=org_b)
    assert not rep_b.ok
    assert any("hueco" in i.problem for i in rep_b.issues)
    assert any("enlaza" in i.problem for i in rep_b.issues)
    assert verify_agent_ledger.main(["--organization-id", str(org_b)]) == 1

    # 3. Superuser rewrites ALL of org A's chain and recomputes hashes + head:
    #    Without anchor -> passes as OK (documented G-REG-09 limit)
    #    With external anchor -> detected (exit code 1)
    with owner_session() as db:
        db.execute(text("SET LOCAL session_replication_role = replica"))
        db.execute(text("DELETE FROM agent_ledger WHERE organization_id = :o"), {"o": org_a})
        db.execute(text("DELETE FROM agent_ledger_heads WHERE organization_id = :o"), {"o": org_a})
        db.commit()
    for i in range(4):
        agent_ledger.record_event(
            organization_id=org_a,
            execution_id=uuid.uuid4(),
            event_type=agent_ledger.EVENT_QUESTION,
            user_id=user_a,
            question_sha256=agent_ledger.sha256_text(f"rewritten-{i}"),
        )

    assert verify_agent_ledger.main(["--organization-id", str(org_a)]) == 0
    assert verify_agent_ledger.main(["--organization-id", str(org_a), "--anchor", str(anchor_path)]) == 1
    anchor_data = json.loads(anchor_path.read_text(encoding="utf-8"))
    with system_session() as db:
        rep_anchor = agent_ledger.verify(db, organization_id=org_a, anchor=anchor_data)
    assert not rep_anchor.ok
    assert any("ancla externa" in i.problem for i in rep_anchor.issues)


def test_fail_closed_no_ledger_means_no_tool_result(isolated_orgs, monkeypatch: pytest.MonkeyPatch):
    org_a, user_a, _, _ = isolated_orgs

    def _boom(**_kwargs: Any) -> dict[str, Any]:
        raise agent_ledger.AgentLedgerWriteError("Fallo simulado de escritura en REG")

    monkeypatch.setattr(agent_ledger, "record_event", _boom)

    with pytest.raises(agent_ledger.AgentLedgerWriteError, match="Fallo simulado"):
        registry.invoke(
            "query_regulation",
            {"query": {"query_type": "parameter", "parameter": "presion", "population": 20000, "scenario": "qmh"}},
            organization_id=org_a,
            granted_scopes=READ_ONLY_SCOPES,
            user_id=user_a,
        )


def test_migration_0030_downgrade_to_0029_preserves_prior_data(temporary_database: Any):
    url = temporary_database()
    cfg = mig.configuration(url)
    command.upgrade(cfg, "head")
    assert mig.prepare_rls(url) is True

    eng = build_engine(url, poolclass=NullPool)
    try:
        # Insert data in 0029 (ipuf_balances) and in 0030 (agent_ledger)
        with eng.begin() as conn:
            org_id = int(conn.execute(text("SELECT id FROM organizations ORDER BY id LIMIT 1")).scalar_one())
            user_id = int(
                conn.execute(
                    text("""
                    INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id)
                    VALUES ('mig30_u', 'mig30@ejemplo.invalid', 'x', 'Mig 30',
                            (SELECT id FROM roles WHERE name = 'admin'), true, :o) RETURNING id
                """),
                    {"o": org_id},
                ).scalar_one()
            )
            net_id = int(
                conn.execute(
                    text("""
                    INSERT INTO networks (code, name, is_active, organization_id)
                    VALUES ('mig30_net', 'Red Mig 30', true, :o) RETURNING id
                """),
                    {"o": org_id},
                ).scalar_one()
            )
            conn.execute(
                text("""
                INSERT INTO ipuf_balances (network_id, period_start, period_end, inflow_m3, inflow_source,
                                           billed_m3, billed_subscribers, created_by)
                VALUES (:r, :ps, :pe, 12345.678, 'macromedicion', 9000.500, 600, :u)
            """),
                {"r": net_id, "ps": date(2026, 3, 1), "pe": date(2026, 3, 31), "u": user_id},
            )
            conn.execute(
                text("""
                INSERT INTO agent_ledger (organization_id, execution_id, event_type, user_id)
                VALUES (:o, CAST(:e AS uuid), 'pregunta', :u)
            """),
                {"o": org_id, "e": str(uuid.uuid4()), "u": user_id},
            )

        # Downgrade to 0029_ipuf_balance and verify 0029 data is intact and 0030 tables are gone
        command.downgrade(cfg, "0029_ipuf_balance")
        with eng.connect() as conn:
            assert conn.execute(text("SELECT to_regclass('public.agent_ledger')")).scalar() is None
            assert conn.execute(text("SELECT to_regclass('public.agent_ledger_heads')")).scalar() is None
            row = conn.execute(
                text("SELECT inflow_m3, billed_m3, billed_subscribers FROM ipuf_balances WHERE network_id = :r"),
                {"r": net_id},
            ).one()
            assert float(row[0]) == pytest.approx(12345.678)
            assert float(row[1]) == pytest.approx(9000.500)
            assert int(row[2]) == 600

        # Upgrade back to head and verify 0030 tables & permissions work again
        command.upgrade(cfg, "head")
        assert mig.prepare_rls(url) is True
        with eng.begin() as conn:
            row = conn.execute(
                text("SELECT inflow_m3, billed_m3, billed_subscribers FROM ipuf_balances WHERE network_id = :r"),
                {"r": net_id},
            ).one()
            assert float(row[0]) == pytest.approx(12345.678)
            assert conn.execute(text("SELECT to_regclass('public.agent_ledger')")).scalar() is not None
    finally:
        eng.dispose()
