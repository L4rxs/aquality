# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: the three migrations go up, down and up again with data, and leave the same schema."""

from __future__ import annotations

import contextlib
import shutil
import subprocess

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import text

from alembic import command
from api.core.connection import build_engine
from scripts import backup
from scripts import compare_schemas as cmp
from scripts import migrations as mig

BEFORE = "0020c_mvt_english"

DATA = """
INSERT INTO networks (id, code, name, is_active) VALUES (901, 'e0a', 'Red E0a', TRUE);
INSERT INTO users (id, role_id, username, email, hashed_password, is_active)
    VALUES (9901, (SELECT id FROM roles WHERE name = 'admin'), 'e0a', 'e0a@prueba.invalid', 'x', TRUE);
INSERT INTO scada_commands (id, valve_id, requested_status, status, user_id, network_id, executed_at) VALUES
    (9001, 'V1', 'open', 'ejecutado', 9901, 901, '2026-12-01 05:00+00'),
    (9002, 'V2', 'closed', 'rechazado', 9901, 901, NULL);
INSERT INTO access_logs (id, user_id, username, ip, action, succeeded, resource, detail) VALUES
    (9003, 9901, 'e0a', '198.51.100.1', 'login', TRUE, '/x', '{"n": 1.50, "ñ": ["á", null]}'),
    (9001, NULL, NULL, NULL, 'login_fallido', FALSE, NULL, NULL),
    (9002, 9901, 'e0a', '198.51.100.1', 'telecontrol_aprobado', TRUE, '/y', '{"comando_id": 9001}')
"""


@pytest.fixture
def new_database():
    from tests.test_f09_alembic import temporary_database

    maker = temporary_database.__wrapped__()
    yield next(maker)
    with contextlib.suppress(StopIteration):
        next(maker)


@pytest.fixture
def earlier_database(new_database):
    """Database at the last revision before this phase, with data."""
    url = new_database()
    command.upgrade(mig.configuration(url), BEFORE)
    engine = build_engine(url)
    with engine.begin() as conn:
        for statement in DATA.split(";\n"):
            conn.execute(text(statement.replace(":", r"\:")))
    engine.dispose()
    return url


def _read(url: str, sql: str) -> list[tuple]:
    engine = build_engine(url)
    with engine.connect() as conn:
        rows = [tuple(r) for r in conn.execute(text(sql))]
    engine.dispose()
    return rows


def _snapshot(url: str) -> dict:
    engine = build_engine(url)
    with engine.connect() as conn:
        found = cmp.snapshot(conn)
    engine.dispose()
    return found


def _without_positions(snapshot: dict) -> dict:
    """PostgreSQL never reuses the number of a dropped column: a second upgrade gives higher ones."""
    return snapshot | {key: [r[:2] + r[3:] for r in snapshot[key]] for key in ("columnas", "comentarios")}


def _privileges(url: str) -> list[tuple]:
    return _read(
        url,
        """SELECT table_name, privilege_type FROM information_schema.role_table_grants
            WHERE grantee = 'aquality_rls' AND table_name IN ('access_logs', 'organizations') ORDER BY 1, 2""",
    )


def test_revision_ids_fit_in_alembic_version():
    revisions = list(ScriptDirectory.from_config(mig.configuration("postgresql://x@localhost/x")).walk_revisions())
    assert not [r.revision for r in revisions if len(r.revision) > 32]
    assert [r.revision for r in revisions[:12]] == [
        "0031_assistant",
        "0030_agent_ledger",
        "0029_ipuf_balance",
        "0028_roughness_calibration",
        "0027_leak_detection",
        "0026_forecast_runs",
        "0025a_app_role",
        "0025_bi_views",
        "0024_service_accounts",
        "0023_recorded_order",
        "0022_chained_access_log",
        "0021_immutable_access_log",
    ]


def test_up_down_and_up_again_with_data(earlier_database):
    url, config = earlier_database, mig.configuration(earlier_database)
    logs = "SELECT * FROM access_logs ORDER BY id"
    orders = "SELECT * FROM scada_commands ORDER BY id"
    before = (_read(url, logs), _read(url, orders), _snapshot(url), _privileges(url))

    command.upgrade(config, "head")
    chained = _read(
        url, "SELECT id, chain_position, previous_fingerprint, row_fingerprint FROM access_logs ORDER BY id"
    )
    assert [(i, p) for i, p, _, _ in chained] == [(9001, 1), (9002, 2), (9003, 3)]
    assert chained[0][2] == "0" * 64 and [c[2] for c in chained[1:]] == [c[3] for c in chained[:-1]]
    assert _read(url, "SELECT * FROM aq_verify_access_logs()") == []
    assert _read(url, "SELECT last_position FROM aq_access_log_head") == [(3,)]
    assert _read(url, "SELECT id, status, recorded_at IS NOT NULL, approved_by FROM scada_commands ORDER BY id") == [
        (9001, "orden_registrada", True, None),
        (9002, "rechazado", False, None),
    ]
    after = _snapshot(url)
    assert _privileges(url) == [("access_logs", "INSERT"), ("access_logs", "SELECT"), ("organizations", "SELECT")]

    command.downgrade(config, BEFORE)
    assert (_read(url, logs), _read(url, orders)) == before[:2]
    assert cmp.differences(before[2], _snapshot(url)) == []
    assert _privileges(url) == before[3]

    command.upgrade(config, "head")
    assert cmp.differences(_without_positions(after), _without_positions(_snapshot(url))) == []
    assert _read(
        url, "SELECT id, chain_position, previous_fingerprint, row_fingerprint FROM access_logs ORDER BY id"
    ) == (chained)


@pytest.mark.skipif(shutil.which("pg_dump") is None, reason="sin pg_dump/pg_restore en el entorno de pruebas")
class TestRestore:
    def _restore(self, source: str, destination: str) -> None:
        dump = subprocess.run(
            ["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-d", source], capture_output=True, check=True
        ).stdout
        subprocess.run(
            ["pg_restore", "--no-owner", "--no-privileges", "--single-transaction", "-d", destination],
            input=dump,
            capture_output=True,
            check=True,
        )

    def test_a_backup_from_before_this_phase_is_migrated(self, earlier_database, new_database):
        url = new_database()
        self._restore(earlier_database, url)
        command.upgrade(mig.configuration(url), "head")
        assert _read(url, "SELECT count(*) FROM access_logs") == [(3,)]
        assert _read(url, "SELECT * FROM aq_verify_access_logs()") == []
        assert _read(url, "SELECT status FROM scada_commands WHERE id = 9001") == [("orden_registrada",)]

    def test_a_new_backup_keeps_the_chain_and_it_goes_on(self, earlier_database, new_database):
        command.upgrade(mig.configuration(earlier_database), "head")
        engine = build_engine(earlier_database)
        with engine.connect() as conn:
            head = backup.access_log_head(conn)
        engine.dispose()
        url = new_database()
        self._restore(earlier_database, url)
        fingerprints = "SELECT id, chain_position, row_fingerprint FROM access_logs ORDER BY id"
        assert _read(url, fingerprints) == _read(earlier_database, fingerprints)
        engine = build_engine(url)
        with engine.begin() as conn:
            assert head and head["posicion"] == 3 and backup._head_problem(conn, head) is None
            place = conn.execute(
                text("INSERT INTO access_logs (action) VALUES ('restauracion_respaldo') RETURNING chain_position")
            ).scalar()
            assert place == 4 and backup.access_log_problems(conn) == []
        engine.dispose()
