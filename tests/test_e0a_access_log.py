# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0a: ``access_logs`` is not modified or deleted, and a change made by skipping that is detected."""

from __future__ import annotations

import contextlib
import threading
import time
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError

from alembic import command
from api.core import access_log
from api.core.connection import build_engine
from api.core.database import SessionLocal
from scripts import backup
from scripts import migrations as mig
from tests.access_log_util import rechain, without_guards

IMMUTABLE = "registro_accesos_inmutable"
VERIFY = text("SELECT chain_position, id, problem FROM aq_verify_access_logs()")


@pytest.fixture(scope="module")
def engine():
    """Its own database: here the chain is broken on purpose."""
    from tests.test_f09_alembic import temporary_database

    maker = temporary_database.__wrapped__()
    url = next(maker)()
    command.upgrade(mig.configuration(url), "head")
    engine = build_engine(url)
    with engine.begin() as conn:
        conn.execute(
            text("""
            INSERT INTO users (id, role_id, username, email, hashed_password, is_active)
            SELECT 9900 + n, r.id, 'e0a_' || n, 'e0a_' || n || '@prueba.invalid', 'x', TRUE
              FROM roles r, generate_series(1, 2) n WHERE r.name = 'operador'
        """)
        )
        for n in range(1, 11):
            conn.execute(
                text("""
                INSERT INTO access_logs (user_id, username, ip, action, detail)
                VALUES (:u, :name, '198.51.100.1', 'login', jsonb_build_object('n', CAST(:n AS integer)))
            """),
                {"u": 9901 + n % 2, "name": f"e0a_{1 + n % 2}", "n": n},
            )
    yield engine
    engine.dispose()
    with contextlib.suppress(StopIteration):
        next(maker)


@pytest.fixture
def conn(engine):
    """Everything a test does is rolled back."""
    with engine.connect() as conn:
        yield conn
        conn.rollback()


def _problems(conn) -> list[tuple]:
    return [tuple(r) for r in conn.execute(VERIFY)]


# ─── Permissions and triggers ────────────────────────────────────────────────


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE access_logs SET action = 'otra' WHERE chain_position = 3",
        "UPDATE access_logs SET user_id = NULL WHERE chain_position = 3",  # by hand, with the user still there
        "DELETE FROM access_logs WHERE chain_position = 3",
        "TRUNCATE access_logs",
        "TRUNCATE users CASCADE",
    ],
)
def test_the_database_rejects_any_change(conn, sql):
    with pytest.raises(DBAPIError, match=IMMUTABLE):
        conn.execute(text(sql))


def test_the_application_role_can_only_read_and_insert_after_every_start(conn):
    conn.execute(text("SELECT aq_grant_rls()"))  # what each start does
    held = conn.execute(
        text("""
        SELECT t, p FROM unnest(ARRAY['access_logs', 'organizations', 'networks', 'aq_access_log_head',
                                      'aq_rls_permissions']) t,
                         unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE']) p
         WHERE has_table_privilege('aquality_rls', t, p)
    """)
    )
    assert {tuple(r) for r in held} == {
        ("access_logs", "SELECT"),
        ("access_logs", "INSERT"),
        ("organizations", "SELECT"),
        *(("networks", p) for p in ("SELECT", "INSERT", "UPDATE", "DELETE")),
    }
    conn.execute(text("SET LOCAL ROLE aquality_rls"))
    with pytest.raises(DBAPIError, match="permission denied"):
        conn.execute(text("DELETE FROM access_logs"))


def test_the_application_role_writes_in_the_same_chain(conn):
    conn.execute(text("SET LOCAL ROLE aquality_rls"))
    conn.execute(text("SELECT set_config('app.org_id', '1', TRUE)"))
    place = conn.execute(text("INSERT INTO access_logs (action) VALUES ('login') RETURNING chain_position")).scalar()
    assert place == 11
    conn.execute(text("RESET ROLE"))
    assert _problems(conn) == []


def test_deleting_a_user_keeps_its_rows_and_the_chain(conn):
    before = conn.execute(text("SELECT count(*) FROM access_logs WHERE user_id = 9901")).scalar()
    conn.execute(text("DELETE FROM users WHERE id = 9901"))
    row = conn.execute(
        text("SELECT count(*), min(username) FROM access_logs WHERE user_id IS NULL AND username = 'e0a_1'")
    ).one()
    assert before and tuple(row) == (before, "e0a_1")
    assert _problems(conn) == []


def test_the_client_does_not_choose_its_place_in_the_chain(conn):
    row = conn.execute(
        text("""
        INSERT INTO access_logs (action, chain_position, previous_fingerprint, row_fingerprint)
        VALUES ('login', 3, repeat('a', 64), repeat('b', 64)) RETURNING chain_position, previous_fingerprint
    """)
    ).one()
    assert row[0] == 11 and row[1] != "a" * 64
    assert _problems(conn) == []


# ─── The owner of the database skips the triggers ────────────────────────────

# What is changed → position where the chain breaks and what the verification says
TAMPERING = {
    "UPDATE access_logs SET action = 'otra' WHERE chain_position = 4": (4, "la fila no coincide con su huella"),
    "UPDATE access_logs SET logged_at = logged_at - interval '1 day' WHERE chain_position = 4": (
        4,
        "la fila no coincide con su huella",
    ),
    "UPDATE access_logs SET username = 'otra' WHERE chain_position = 4": (4, "la fila no coincide con su huella"),
    "DELETE FROM access_logs WHERE chain_position = 4": (5, "faltan filas antes de esta"),
    "DELETE FROM access_logs WHERE chain_position = 1": (2, "faltan filas antes de esta"),
    "DELETE FROM access_logs WHERE chain_position > 8": (8, "faltan filas al final: la última debía ser la 10"),
    "DELETE FROM access_logs": (0, "faltan filas al final: la última debía ser la 10"),
    "DELETE FROM aq_access_log_head": (10, "falta el registro de la última posición"),
}


@pytest.mark.parametrize("sql", TAMPERING)
def test_a_change_that_skips_the_triggers_is_detected(conn, sql):
    assert _problems(conn) == []
    with without_guards(conn):
        conn.execute(text(sql))
    place, problem = TAMPERING[sql]
    found = _problems(conn)
    assert (found[0][0], found[0][2]) == (place, problem)
    assert backup.access_log_problems(conn)[0] == f"registro de accesos, posición {place}: {problem}"


def test_a_row_with_its_own_fingerprint_redone_breaks_the_next_link(conn):
    with without_guards(conn):
        conn.execute(text("UPDATE access_logs SET action = 'otra' WHERE chain_position = 4"))
        conn.execute(
            text("UPDATE access_logs a SET row_fingerprint = aq_access_log_fingerprint(a) WHERE chain_position = 4")
        )
    assert [(p, problem) for p, _, problem in _problems(conn)] == [(5, "no enlaza con la fila anterior")]


def test_the_last_row_redone_does_not_match_the_head(conn):
    with without_guards(conn):
        conn.execute(text("UPDATE access_logs SET action = 'otra' WHERE chain_position = 10"))
        conn.execute(
            text("UPDATE access_logs a SET row_fingerprint = aq_access_log_fingerprint(a) WHERE chain_position = 10")
        )
    assert [(p, problem) for p, _, problem in _problems(conn)] == [(10, "la última fila no es la que se registró")]


def test_the_whole_chain_redone_is_only_revealed_by_the_backup_manifest(conn):
    """The known limit: whoever owns the database can recompute everything. The copy of the head reveals it."""
    head = backup.access_log_head(conn)
    assert head and head["posicion"] == 10 and backup._head_problem(conn, head) is None
    with without_guards(conn):
        conn.execute(text("UPDATE access_logs SET username = 'otra' WHERE chain_position = 4"))
        rechain(conn)
    assert _problems(conn) == []
    assert backup._head_problem(conn, head) == (
        "registro de accesos, posición 10: la huella no es la que anotó el respaldo"
    )
    with without_guards(conn):
        conn.execute(text("DELETE FROM access_logs WHERE chain_position = 4"))
        rechain(conn)
    assert _problems(conn) == []
    assert "falta la fila" in str(backup._head_problem(conn, head))


# ─── Writes at the same time ─────────────────────────────────────────────────


def test_simultaneous_writes_leave_no_gaps_or_deadlocks(engine):
    failures: list[DBAPIError] = []

    def write():
        try:
            for _ in range(20):
                with engine.begin() as conn:
                    conn.execute(text("INSERT INTO access_logs (user_id, action) VALUES (9902, 'login')"))
        except DBAPIError as exc:
            failures.append(exc)

    with engine.connect() as conn:
        first = conn.execute(text("SELECT last_position FROM aq_access_log_head")).scalar_one()
    threads = [threading.Thread(target=write) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not failures
    with engine.connect() as conn:
        assert conn.execute(text("SELECT last_position FROM aq_access_log_head")).scalar_one() == first + 160
        assert _problems(conn) == []


def test_a_rolled_back_write_leaves_no_gap(engine):
    with engine.connect() as conn:
        conn.execute(text("INSERT INTO access_logs (action) VALUES ('login')"))
        conn.rollback()
        conn.execute(text("INSERT INTO access_logs (action) VALUES ('login')"))
        conn.commit()
        assert _problems(conn) == []


def test_an_open_transaction_does_not_hold_the_request(client, monkeypatch, caplog):
    """A write stuck in an open transaction: the log gives up its turn, says so, and the request goes on."""
    monkeypatch.setattr(access_log, "LOCK_TIMEOUT", "300ms")
    action = f"prueba_{uuid.uuid4().hex[:8]}"
    with SessionLocal() as holder:
        holder.execute(text("INSERT INTO access_logs (action) VALUES ('login')"))
        start = time.monotonic()
        access_log.register(action)
        assert 0.25 < time.monotonic() - start < 3
        holder.rollback()
    assert any("No se pudo escribir en access_logs" in r.getMessage() for r in caplog.records)
    access_log.register(action)
    with SessionLocal() as s:
        assert s.execute(text("SELECT count(*) FROM access_logs WHERE action = :a"), {"a": action}).scalar() == 1
        # The timeout belongs to that transaction: it does not stay in the connection of the pool
        assert s.execute(text("SHOW lock_timeout")).scalar() == "0"


def test_the_wait_is_a_lock_and_not_a_failure_of_the_chain(engine):
    with engine.connect() as holder, engine.connect() as other:
        holder.execute(text("INSERT INTO access_logs (action) VALUES ('login')"))
        other.execute(text("SET LOCAL lock_timeout = '200ms'"))
        with pytest.raises(OperationalError, match="lock timeout"):
            other.execute(text("INSERT INTO access_logs (action) VALUES ('login')"))
        holder.rollback()
