# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E3a: migration 0031 up, down and up again, also from the revision the installed versions come from."""

from __future__ import annotations

from alembic import command
from scripts import migrations as mig
from tests.test_e0a_revisions import _read, _snapshot, _without_positions, new_database  # noqa: F401

TABLES = ["assistant_approvals", "assistant_messages", "assistant_sessions", "assistant_settings"]
LEDGER = "SELECT chain_position, row_fingerprint, question_sha256 FROM agent_ledger ORDER BY id"
OLD_ROW = """
    INSERT INTO organizations (id, code, name) VALUES (901, 'e3', 'Org E3');
    INSERT INTO users (id, organization_id, role_id, username, email, hashed_password, is_active)
        VALUES (901, 901, (SELECT id FROM roles WHERE name = 'admin'), 'e3', 'e3@prueba.invalid', 'x', TRUE);
    INSERT INTO agent_ledger (organization_id, execution_id, event_type, user_id, question_sha256)
        VALUES (901, gen_random_uuid(), 'pregunta', 901, repeat('b', 64));
"""


def _tables(url: str) -> list[str]:
    return [r[0] for r in _read(url, "SELECT tablename FROM pg_tables WHERE tablename LIKE 'assistant%' ORDER BY 1")]


def test_up_down_and_up_again(new_database) -> None:  # noqa: F811
    url = new_database()
    config = mig.configuration(url)
    command.upgrade(config, "0030_agent_ledger")
    from sqlalchemy import text

    from api.core.connection import build_engine

    engine = build_engine(url)
    with engine.begin() as conn:
        conn.execute(text(OLD_ROW))
    engine.dispose()
    before, rows = _snapshot(url), _read(url, LEDGER)
    assert len(rows) == 1
    command.upgrade(config, "head")
    after = _snapshot(url)
    assert _tables(url) == TABLES
    assert _read(url, LEDGER) == rows  # the chain that was already stored is not touched
    permissions = _read(url, "SELECT table_name FROM aq_rls_permissions WHERE table_name LIKE 'assistant%' ORDER BY 1")
    assert [r[0] for r in permissions] == TABLES
    command.downgrade(config, "0030_agent_ledger")
    assert _tables(url) == []
    assert _without_positions(_snapshot(url)) == _without_positions(before)
    assert _read(url, LEDGER) == rows
    command.upgrade(config, "head")
    assert _without_positions(_snapshot(url)) == _without_positions(after)


def test_from_0014_to_head_and_back(new_database) -> None:  # noqa: F811
    url = new_database()
    config = mig.configuration(url)
    command.upgrade(config, "0014_gestion_usuarios")
    command.upgrade(config, "head")
    assert _tables(url) == TABLES
    command.downgrade(config, "0014_gestion_usuarios")
    assert _tables(url) == []
    command.upgrade(config, "head")
    assert _tables(url) == TABLES


def test_every_table_is_closed_by_default(new_database) -> None:  # noqa: F811
    url = new_database()
    command.upgrade(mig.configuration(url), "head")
    protected = _read(url, "SELECT relname FROM pg_class WHERE relname LIKE 'assistant%' AND relrowsecurity ORDER BY 1")
    assert [r[0] for r in protected if r[0] in TABLES] == TABLES
