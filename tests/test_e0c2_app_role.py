# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0c2 (ADR 0020): the application does not connect as the owner of the database.

The whole suite runs that way; here are the attacks on that user, the permissions of each role and the work
that used to need the owner: partitions, views of the reports and statistics. PostgreSQL skips some of it with
only a warning when the permission is missing, so the result is checked, not just that nothing failed.
"""

from __future__ import annotations

import secrets
from datetime import date
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from alembic import command
from api.core import bi_views, rls
from api.core.connection import build_engine
from api.core.database import engine, system_session, task_session
from api.services import partitioning
from scripts import migrations as mig
from tests.owner_db import OWNER_URL, owner_session, owner_sql
from tests.test_f09_alembic import temporary_database  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parent.parent
DENIED = "permission denied|must be owner|must be member|must be superuser|must be able to SET ROLE"

# Relations of the platform, without the ones of the extensions
RELATIONS = """
    SELECT c.oid, c.relname, c.relkind, c.relrowsecurity, c.relispartition FROM pg_class c
     WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
       AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                          AND d.objid = c.oid AND d.deptype = 'e')
"""


@pytest.fixture(scope="module")
def login():
    """The connection of the API and the workers, without the modes of ``api.core.rls``."""
    bare = build_engine(engine.url.render_as_string(hide_password=False), poolclass=NullPool)
    yield bare
    bare.dispose()


@pytest.fixture
def owner():
    """Session of the owner; what it does is rolled back."""
    with owner_session() as db:
        yield db
        db.rollback()


# ─── The user of the application ────────────────────────────────────────────


def test_the_suite_connects_as_the_application(client):
    """If it ran as the owner, none of the other tests would prove anything."""
    assert engine.url.username == mig.APP_LOGIN
    with system_session() as db:
        assert tuple(db.execute(text("SELECT session_user, current_user")).one()) == (mig.APP_LOGIN, rls.SYSTEM_ROLE)
    with rls.context(rls.for_organization(1)), task_session() as db:
        assert tuple(db.execute(text("SELECT session_user, current_user")).one()) == (mig.APP_LOGIN, rls.RLS_ROLE)


def test_the_roles_have_no_privilege_of_the_server(owner):
    rows = owner.execute(
        text("""
        SELECT rolname, rolcanlogin, rolinherit,
               rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication AS privileged,
               EXISTS (SELECT 1 FROM pg_shdepend d WHERE d.refclassid = 'pg_authid'::regclass
                          AND d.refobjid = r.oid AND d.deptype = 'o') AS owns_something,
               ARRAY(SELECT m.roleid::regrole::text || ':' || m.inherit_option || ':' || m.set_option || ':'
                            || m.admin_option FROM pg_auth_members m WHERE m.member = r.oid ORDER BY 1) AS member_of
          FROM pg_roles r WHERE rolname IN ('aquality_app_login', 'aquality_system', 'aquality_rls') ORDER BY 1
    """)
    ).all()
    assert [tuple(r) for r in rows] == [
        ("aquality_app_login", True, False, False, False,
         ["aquality_rls:false:true:false", "aquality_system:false:true:false"]),
        ("aquality_rls", False, True, False, False, []),
        ("aquality_system", False, True, False, False, []),
    ]  # fmt: skip


def test_without_a_role_it_reads_and_writes_nothing(login):
    with login.connect() as conn:
        relations = conn.execute(text(RELATIONS)).all()
        assert len(relations) > 80
        reachable = conn.execute(
            text(f"""
            SELECT r.relname FROM ({RELATIONS}) r
             WHERE CASE WHEN r.relkind = 'S' THEN has_sequence_privilege(r.oid, 'USAGE, SELECT, UPDATE')
                        ELSE has_any_column_privilege(r.oid, 'SELECT, INSERT, UPDATE, REFERENCES')
                             OR has_table_privilege(r.oid, 'DELETE, TRUNCATE, TRIGGER, MAINTAIN') END
        """)
        ).scalars()
        assert list(reachable) == []
        definers = conn.execute(
            text("""
            SELECT proname FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND prosecdef
               AND has_function_privilege(oid, 'EXECUTE')
        """)
        ).scalars()
        assert list(definers) == []
    for sql in (
        "SELECT count(*) FROM networks",
        "SELECT hashed_password FROM users",
        "INSERT INTO alerts (type) VALUES ('x')",
        "UPDATE networks SET name = 'x'",
        "DELETE FROM users",
        "CREATE TEMP TABLE x (y int)",
        "SELECT aq_taken_network_codes('')",
    ):
        with login.connect() as conn, pytest.raises(DBAPIError, match=DENIED):
            conn.execute(text(sql))


ATTACKS = [
    # The schema
    "CREATE TABLE public.intruso (x int)",
    "CREATE SCHEMA intruso",
    "CREATE FUNCTION public.intruso() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    "ALTER TABLE networks ADD COLUMN intruso int",
    "DROP TABLE alerts",
    "DROP TABLE telemetry_raw_pdefault",
    "TRUNCATE access_logs",
    "TRUNCATE users CASCADE",
    "CREATE EXTENSION dblink",
    # The protections
    "ALTER TABLE access_logs DISABLE TRIGGER ALL",
    "DROP TRIGGER tr_rule_endorsements_immutable ON rule_endorsements",
    "ALTER TABLE users DISABLE ROW LEVEL SECURITY",
    "DROP POLICY aq_isolation ON users",
    "CREATE POLICY intruso ON users USING (true)",
    "SET session_replication_role = replica",
    "CREATE OR REPLACE FUNCTION public.aq_visible_networks() RETURNS integer[] LANGUAGE sql AS 'SELECT NULL::int[]'",
    # The access log
    "UPDATE access_logs SET action = 'otra'",
    "DELETE FROM access_logs",
    "SELECT * FROM aq_access_log_head",
    "UPDATE aq_access_log_head SET last_position = 0",
    # The permissions
    "UPDATE aq_rls_permissions SET permissions = ARRAY['DELETE']",
    "SELECT aq_grant_rls()",
    "SELECT aq_grant_bi()",
    # The server
    "SELECT rolpassword FROM pg_authid",
    "SELECT passwd FROM pg_shadow",
    "CREATE ROLE intruso SUPERUSER",
    "ALTER ROLE aquality_app_login SUPERUSER",
    "ALTER ROLE aquality_system BYPASSRLS",
    "GRANT pg_read_server_files TO aquality_app_login",
    "SET ROLE {owner}",
    "SET SESSION AUTHORIZATION {owner}",
    "SET ROLE grafana_bi",
    "COPY (SELECT 1) TO PROGRAM 'id'",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT lo_import('/etc/passwd')",
    # Views without RLS, and partitions around the policies of the parent
    "SELECT * FROM mv_network_pipes",
    "SELECT * FROM telemetry_raw_pdefault",
    "INSERT INTO telemetry_raw_pdefault SELECT * FROM telemetry_raw",
]


@pytest.mark.parametrize("role", [None, "aquality_system", "aquality_rls"])
@pytest.mark.parametrize("sql", ATTACKS)
def test_no_role_of_the_application_can(login, role, sql):
    with login.connect() as conn:
        if role:
            conn.execute(text(f"SET ROLE {role}"))
            conn.execute(text("SELECT set_config('app.org_id', '1', false)"))
        with pytest.raises(DBAPIError, match=DENIED):
            conn.execute(text(sql.format(owner=make_url(OWNER_URL).username)))
        conn.rollback()


@pytest.mark.parametrize("role", ["aquality_system", "aquality_rls"])
@pytest.mark.parametrize("sql", ["CREATE DATABASE intruso", "ALTER SYSTEM SET log_statement = 'all'"])
def test_nor_outside_a_transaction(login, role, sql):
    with login.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text(f"SET ROLE {role}"))
        with pytest.raises(DBAPIError, match=DENIED):
            conn.execute(text(sql))


@pytest.mark.parametrize("role", ["aquality_system", "aquality_rls"])
def test_it_cannot_pass_its_permissions_on(login, role):
    """PostgreSQL answers with a warning, so what is checked is that nobody received anything."""
    with login.connect() as conn:
        conn.execute(text(f"SET ROLE {role}"))
        conn.execute(text("GRANT ALL ON users TO PUBLIC"))
        conn.execute(text("GRANT SELECT ON users TO grafana_bi"))
        conn.execute(text("RESET ROLE"))
        assert not conn.execute(text("SELECT has_any_column_privilege('users', 'SELECT')")).scalar()
        assert not conn.execute(text("SELECT has_any_column_privilege('grafana_bi', 'users', 'SELECT')")).scalar()
        conn.rollback()


def test_the_system_role_inserts_in_the_access_log_and_the_chain_holds(login):
    with login.connect() as conn:
        conn.execute(text("SET LOCAL ROLE aquality_system"))
        conn.execute(text("INSERT INTO access_logs (action) VALUES ('login')"))
        assert conn.execute(text("SELECT * FROM aq_verify_access_logs()")).all() == []
        conn.rollback()


# ─── Policies and permissions ───────────────────────────────────────────────


def _bad_policies(db) -> dict[str, list]:
    """Tables with RLS whose policies for the system mode are not exactly the expected one."""
    rows = db.execute(
        text(f"""
        SELECT r.relname, ARRAY(SELECT p.polname || ' ' || p.polcmd::text || ' ' || p.polpermissive || ' '
                                       || p.polroles::regrole[]::text || ' ' || pg_get_expr(p.polqual, p.polrelid)
                                       || ' ' || coalesce(pg_get_expr(p.polwithcheck, p.polrelid), '-')
                                  FROM pg_policy p WHERE p.polrelid = r.oid
                                   AND (p.polname = 'aq_system' OR 'aquality_system'::regrole = ANY (p.polroles)))
          FROM ({RELATIONS}) r WHERE r.relrowsecurity AND NOT r.relispartition
    """)
    ).all()
    assert len(rows) > 40
    return {name: found for name, found in rows if found != ["aq_system * true {aquality_system} true true"]}


def test_every_table_with_rls_has_one_system_policy(owner):
    assert _bad_policies(owner) == {}, "Agregue en su migración la política aq_system (como en 0025a_app_role)"


def test_a_new_table_without_the_policy_is_caught(owner):
    owner.execute(text("CREATE TABLE prueba_e0c2 (id int, network_id int)"))
    owner.execute(text("ALTER TABLE prueba_e0c2 ENABLE ROW LEVEL SECURITY"))
    assert _bad_policies(owner) == {"prueba_e0c2": []}


def test_the_system_role_only_works_with_the_data(owner):
    """Every table, except the ones of the migrations; and the list is the same after another start."""
    owner.execute(text("GRANT UPDATE, DELETE ON access_logs TO aquality_system"))
    owner.execute(text("SELECT aq_grant_rls()"))  # what `init` does on every start
    rows = owner.execute(
        text(f"""
        SELECT r.relname, r.relkind, r.relispartition,
               ARRAY(SELECT x FROM unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES',
                                                'TRIGGER', 'MAINTAIN']) x
                      WHERE has_table_privilege('aquality_system', r.oid, x))
          FROM ({RELATIONS}) r WHERE r.relkind <> 'S'
    """)
    ).all()
    restricted = {"access_logs": ["SELECT", "INSERT"], "service_accounts": ["SELECT", "INSERT", "UPDATE"],
                  "organizations": ["SELECT"], "forecast_runs": ["SELECT", "INSERT"],
                  "night_flows": ["SELECT", "INSERT", "UPDATE"],
                  "calibration_roughness_groups": ["SELECT", "INSERT"],
                  "ipuf_balances": ["SELECT", "INSERT"],
                  "agent_ledger": ["SELECT", "INSERT"],
                  "agent_ledger_heads": [],
                  "assistant_settings": ["SELECT"],
                  "assistant_sessions": ["SELECT", "DELETE"],
                  "assistant_messages": ["SELECT", "UPDATE"],
                  "assistant_approvals": ["SELECT", "UPDATE"]}  # fmt: skip
    for name, kind, partition, held in rows:
        if name == "alembic_version" or name == "migraciones_sql" or name.startswith("aq_") or partition:
            expected = []
        elif kind == "m":
            expected = ["MAINTAIN"]
        elif kind == "v":
            expected = ["SELECT"]
        else:
            expected = restricted.get(name, ["SELECT", "INSERT", "UPDATE", "DELETE"])
        assert held == expected, name


def test_each_definer_function_is_fixed_and_closed(owner):
    rows = owner.execute(
        text("""
        SELECT p.oid::regprocedure::text, coalesce(array_to_string(p.proconfig, ';'), ''),
               EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
                        WHERE a.grantee = 0) AS open_to_public,
               ARRAY(SELECT g FROM unnest(ARRAY['aquality_rls', 'aquality_system']) g
                      WHERE has_function_privilege(g, p.oid, 'EXECUTE'))
          FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace AND p.prosecdef
           AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_proc'::regclass
                              AND d.objid = p.oid AND d.deptype = 'e')
    """)
    ).all()
    both, system = ["aquality_rls", "aquality_system"], ["aquality_system"]
    assert {name: roles for name, _, _, roles in rows} == {
        "aq_single_org()": both,
        "aq_visible_networks()": both,
        "aq_restricted_user()": both,
        "aq_taken_network_codes(text)": both,
        "aq_analyze_network_model()": both,
        "aq_verify_access_logs()": system,
        "aq_agent_ledger_heads()": system,
        "aq_ensure_month_partition(text,date)": system,
        "aq_retain_partitions(text,integer)": system,
        "aq_default_partition_rows(text)": system,
        "aq_fill_organization()": [],
        "access_logs_chain()": [],
        "agent_ledger_chain()": [],
    }
    for name, config, open_to_public, _ in rows:
        assert config == "search_path=public, pg_temp", name
        assert not open_to_public, name


# ─── Abusing the functions that run as the owner ────────────────────────────


@pytest.mark.parametrize(
    "call",
    [
        "aq_ensure_month_partition('users', CURRENT_DATE)",
        "aq_ensure_month_partition('access_logs', CURRENT_DATE)",
        "aq_ensure_month_partition(NULL, CURRENT_DATE)",
        "aq_ensure_month_partition('telemetry_raw', NULL)",
        "aq_ensure_month_partition('telemetry_raw', 'infinity')",
        "aq_ensure_month_partition('telemetry_raw', '0001-01-01')",
        "aq_ensure_month_partition('telemetry_raw; DROP TABLE users', CURRENT_DATE)",
        "aq_retain_partitions('users', 1)",
        "aq_retain_partitions('telemetry_raw', 0)",
        "aq_retain_partitions('telemetry_raw', -5)",
        "aq_retain_partitions('telemetry_raw', NULL)",
        "aq_retain_partitions(NULL, 1)",
        "aq_default_partition_rows('users')",
        "aq_default_partition_rows('pg_authid')",
        "aq_default_partition_rows(NULL)",
    ],
)
def test_the_functions_only_accept_the_known_tables(login, call):
    with login.connect() as conn:
        conn.execute(text("SET ROLE aquality_system"))
        with pytest.raises(DBAPIError, match="particionadas por mes|mes de la partición|al menos 1 mes"):
            conn.execute(text(f"SELECT public.{call}"))


def test_a_temporary_table_does_not_deceive_them(login):
    """``pg_temp`` goes last in their search_path: a table with the name of a real one is not read."""
    fakes = "networks (id int, organization_id int, code text)", "organizations (id int)"
    fakes += "user_networks (user_id int, network_id int)", "access_logs (chain_position bigint)"
    asked = "SELECT aq_visible_networks(), aq_restricted_user(), ARRAY(SELECT aq_taken_network_codes('') ORDER BY 1)"
    with login.connect() as conn:
        conn.execute(text("SET ROLE aquality_rls"))
        conn.execute(text("SELECT set_config('app.org_id', '1', false), set_config('app.user_id', '1', false)"))
        before = conn.execute(text(asked)).one()
        for fake in fakes:
            conn.execute(text(f"CREATE TEMP TABLE {fake}"))
        conn.execute(text("INSERT INTO pg_temp.networks VALUES (99999, 1, 'intruso')"))
        conn.execute(text("INSERT INTO pg_temp.user_networks VALUES (1, 99999)"))
        assert conn.execute(text(asked)).one() == before
        conn.rollback()


# ─── What used to need the owner ────────────────────────────────────────────


def _warnings(task) -> list[str]:
    """Runs ``task`` and returns the warnings PostgreSQL gave about permissions."""
    from sqlalchemy import event

    seen: list[str] = []

    def listen(dbapi_connection, *_):
        dbapi_connection.add_notice_handler(lambda d: seen.append(d.message_primary or ""))

    event.listen(engine, "connect", listen)
    engine.dispose()  # so every connection has the handler
    try:
        task()
    finally:
        event.remove(engine, "connect", listen)
        engine.dispose()
    return [m for m in seen if "denied" in m or "skipping" in m]


def test_the_warnings_are_heard():
    """The control of the tests below: this is what PostgreSQL answers instead of an error."""

    def analyze():
        with system_session() as db:
            db.execute(text("ANALYZE nodes"))

    assert _warnings(analyze) == ['permission denied to analyze "nodes", skipping it']


def _beat_tasks() -> list[str]:
    from core.celery_app import celery_app

    return sorted({entry["task"] for entry in celery_app.conf.beat_schedule.values()})


@pytest.fixture
def without_leftovers(monkeypatch):
    """The scheduled tasks calculate for real: what they add is deleted, or other tests find data they do not expect.

    The simulation of each network runs here and not in the worker, which would write after the clean-up. It also
    replaces what was there: it deactivates the previous alerts and overwrites the results of the same hours. Both
    come back at the end; if they do not, the tests that read the current pressure alerts depend on the order.
    """
    from api.tasks.simulation_tasks import simulate_network_task

    def inline(args):
        result = simulate_network_task.apply(args=args)
        assert result.successful(), result.result
        return result

    monkeypatch.setattr(simulate_network_task, "apply_async", inline)
    tables = ("alerts", "quality_results", "water_balance", "simulations")
    with owner_session() as db:
        last = {t: db.execute(text(f"SELECT coalesce(max(id), 0) FROM {t}")).scalar() for t in tables}
        active = list(db.execute(text("SELECT id FROM alerts WHERE is_active")).scalars())
        db.execute(text("DROP TABLE IF EXISTS results_before"))  # of a run that was interrupted
        db.execute(text("CREATE UNLOGGED TABLE results_before AS SELECT * FROM simulation_results"))
    try:
        yield
    finally:
        with owner_session() as db:
            for table in tables:  # deleting a simulation also deletes its results
                db.execute(text(f"DELETE FROM {table} WHERE id > :i"), {"i": last[table]})
            db.execute(
                text("UPDATE alerts SET is_active = TRUE WHERE id = ANY(:ids) AND NOT is_active"), {"ids": active}
            )
            db.execute(
                text("""
                INSERT INTO simulation_results SELECT * FROM results_before
                ON CONFLICT (network_id, node_id, "timestamp") DO NOTHING
            """)
            )
            db.execute(text("DROP TABLE results_before"))


@pytest.mark.parametrize("name", _beat_tasks())
def test_every_scheduled_task_runs_without_the_owner(name, without_leftovers):
    from core.celery_app import celery_app

    celery_app.loader.import_default_modules()
    entry = next(e for e in celery_app.conf.beat_schedule.values() if e["task"] == name)
    outcome = []

    def run():
        with rls.context(rls.CLOSED):  # beat sends no context: the task itself chooses the system mode
            outcome.append(celery_app.tasks[name].apply(args=entry.get("args", ()), kwargs=entry.get("kwargs", {})))

    assert _warnings(run) == []
    assert outcome[0].successful(), outcome[0].result


def test_the_views_are_really_vacuumed_and_the_failure_is_told():
    seen = "SELECT vacuum_count FROM pg_stat_all_tables WHERE relname = 'mv_network_pipes'"
    with owner_session() as db:
        db.execute(text("SELECT pg_stat_force_next_flush()"))
        before = db.execute(text(seen)).scalar()
    assert _warnings(lambda: bi_views.vacuum() == [] or pytest.fail("vistas sin VACUUM")) == []
    with owner_session() as db:
        assert db.execute(text(seen)).scalar() > before
        db.execute(text("REVOKE MAINTAIN ON mv_network_pipes FROM aquality_system"))
    try:
        assert bi_views.vacuum() == ["mv_network_pipes"]
        assert bi_views.refresh() == ["mv_network_pipes"]
    finally:
        with owner_session() as db:
            db.execute(text("SELECT aq_grant_rls()"))
    assert bi_views.refresh() == []


def test_a_connection_does_not_go_back_to_the_pool_with_the_role():
    bi_views.vacuum()
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        assert conn.execute(text("SELECT current_user")).scalar() == mig.APP_LOGIN


@pytest.mark.parametrize("context", [rls.SYSTEM, rls.for_organization(1)], ids=["system", "organization"])
def test_loading_a_model_updates_the_statistics(context):
    """Before E0c2 it was already skipped, with a warning, for every model loaded by a user."""
    seen = "SELECT sum(analyze_count) FROM pg_stat_all_tables WHERE relname IN ('nodes', 'pipes')"
    with owner_session() as db:
        before = db.execute(text(seen)).scalar()

    def analyze():
        with rls.context(context), task_session() as db:
            db.execute(text("SELECT public.aq_analyze_network_model()"))

    assert _warnings(analyze) == []
    with owner_session() as db:
        assert db.execute(text(seen)).scalar() == before + 2


def test_partitions_over_a_change_of_year(db):
    """The monthly task in december: new months, retention and the rows of the default partition."""
    try:
        db.execute(
            text("""INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
                    VALUES (1, 'X', '2044-12-31 23:59:59+00', 'presion', 1),
                           (1, 'X', '2045-01-01 00:00:00+00', 'presion', 2)""")
        )
        rows = partitioning.status(db)["telemetry_raw"]["filas_en_defecto"]
        assert rows >= 2
        made = partitioning.ensure_partitions(db, 1, today=date(2044, 12, 31), tables=("telemetry_raw",))
        assert made == {"telemetry_raw": ["telemetry_raw_p204412", "telemetry_raw_p204501"]}
        assert partitioning.status(db)["telemetry_raw"]["filas_en_defecto"] == rows - 2
        found = db.execute(
            text("SELECT tableoid::regclass::text FROM telemetry_raw WHERE timestamp >= '2044-12-01' ORDER BY value")
        ).scalars()
        assert list(found) == ["telemetry_raw_p204412", "telemetry_raw_p204501"]
        # The new partition is as closed as the others, without waiting for the next start
        with pytest.raises(DBAPIError, match="permission denied"), db.begin_nested():
            db.execute(text("SELECT * FROM telemetry_raw_p204501"))
        assert db.execute(text("SELECT relrowsecurity FROM pg_class WHERE relname = 'telemetry_raw_p204501'")).scalar()
    finally:
        db.rollback()


# ─── The migration ──────────────────────────────────────────────────────────

GRANTS = """
    SELECT 'table' AS kind, c.relname::text AS name, a.grantee::regrole::text AS who, a.privilege_type AS what
      FROM pg_class c, aclexplode(coalesce(c.relacl, acldefault(CASE WHEN c.relkind = 'S' THEN 's' ELSE 'r' END::"char",
                                                                c.relowner))) a
     WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'm', 'S')
    UNION ALL
    SELECT 'function', p.oid::regprocedure::text, a.grantee::regrole::text, a.privilege_type
      FROM pg_proc p, aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
     WHERE p.pronamespace = 'public'::regnamespace AND (p.proname LIKE 'aq\\_%' OR p.proname LIKE 'access\\_%')
    UNION ALL
    SELECT 'schema', n.nspname, a.grantee::regrole::text, a.privilege_type
      FROM pg_namespace n, aclexplode(n.nspacl) a WHERE n.nspname = 'public'
    UNION ALL
    SELECT 'database', '', a.grantee::regrole::text, a.privilege_type
      FROM pg_database d, aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a WHERE d.datname = current_database()
    UNION ALL
    SELECT 'policy', tablename, policyname, roles::text || cmd || coalesce(qual, '') || coalesce(with_check, '')
      FROM pg_policies WHERE schemaname = 'public'
    ORDER BY 1, 2, 3, 4
"""


def _photo(url: str) -> dict:
    from scripts import compare_schemas

    bare = build_engine(url)
    try:
        with bare.connect() as conn:
            return {**compare_schemas.snapshot(conn), "permisos": [tuple(r) for r in conn.execute(text(GRANTS))]}
    finally:
        bare.dispose()


def _changes(before: dict, after: dict) -> dict:
    """What is in only one of the two photos, by part."""

    def lines(part) -> set[str]:
        return set(map(str, part.items() if isinstance(part, dict) else part))

    return {part: sorted(lines(before[part]) ^ lines(after[part])) for part in before if before[part] != after[part]}


def test_the_downgrade_leaves_everything_as_it_was(temporary_database):  # noqa: F811
    url = temporary_database()
    command.upgrade(mig.configuration(url), "0025_bi_views")
    mig.prepare_rls(url)
    mig.prepare_bi(url)
    bare = build_engine(url)
    with bare.begin() as conn:
        conn.execute(
            text("""INSERT INTO networks (code, name, is_active) VALUES ('e0c2', 'E0c2', TRUE);
                    INSERT INTO access_logs (action) VALUES ('login'), ('logout');
                    INSERT INTO telemetry_raw (network_id, node_id, timestamp, sensor_type, value)
                    SELECT id, 'N', now() - m * interval '1 month', 'presion', m FROM networks, generate_series(0, 5) m
                     WHERE code = 'e0c2'""")
        )
    before = _photo(url)
    command.upgrade(mig.configuration(url), "0025a_app_role")
    after = _photo(url)
    # Nothing of the tables that already existed changes: only functions, one column and permissions
    # Of the tables that already existed, only aq_rls_permissions changes: it gains a column
    changes = _changes(before, after)
    assert set(changes) == {"columnas", "restricciones", "comentarios", "funciones", "datos", "permisos"}
    for part in ("columnas", "restricciones", "comentarios", "datos"):
        assert all("aq_rls_permissions" in line[:40] for line in changes[part]), changes[part]
    command.downgrade(mig.configuration(url), "0025_bi_views")
    assert _changes(before, _photo(url)) == {}
    command.downgrade(mig.configuration(url), "0014")
    command.upgrade(mig.configuration(url), "0025a_app_role")
    with bare.connect() as conn:
        assert conn.execute(text("SELECT count(*), sum(value) FROM telemetry_raw")).one() == (6, 15)
        assert conn.execute(text("SELECT count(*) FROM access_logs")).scalar() == 2
        assert _bad_policies(conn) == {}
    again = _photo(url)
    assert [p for p in again["permisos"] if "aquality" in str(p)] == [
        p for p in after["permisos"] if "aquality" in str(p)
    ]
    assert again["funciones"] == after["funciones"]
    bare.dispose()


def test_a_downgrade_does_not_close_the_login_of_another_database(temporary_database, login):  # noqa: F811
    """The role belongs to the server; this suite keeps connecting with it."""
    url = temporary_database()
    command.upgrade(mig.configuration(url), "head")
    command.downgrade(mig.configuration(url), "0025_bi_views")
    with login.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar() == 1


# ─── Passwords ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("password", ["corta", "GENERAR_CON_OPENSSL_RAND_HEX_32", "la-misma-que-la-del-dueno"])
def test_a_bad_password_stops_the_start_and_says_what_to_do(monkeypatch, password):
    url = make_url(OWNER_URL).set(password="la-misma-que-la-del-dueno").render_as_string(hide_password=False)
    monkeypatch.setenv("APP_DB_PASSWORD", password)
    with pytest.raises(SystemExit, match="APP_DB_PASSWORD") as failure:
        mig.activate_app_login(url)
    assert password not in str(failure.value)


def test_it_cannot_be_the_one_of_grafana(monkeypatch):
    shared = secrets.token_hex(32)
    monkeypatch.setenv("APP_DB_PASSWORD", shared)
    monkeypatch.setenv("GRAFANA_BI_PASSWORD", shared)
    with pytest.raises(SystemExit, match="GRAFANA_BI_PASSWORD"):
        mig.activate_app_login(OWNER_URL)


def test_without_the_variable_nothing_changes(monkeypatch, login):
    monkeypatch.delenv("APP_DB_PASSWORD", raising=False)
    assert mig.activate_app_login(OWNER_URL) is False
    with login.connect() as conn:
        assert conn.execute(text("SELECT 1")).scalar() == 1


def _stored_settings(role: str) -> list:
    return owner_sql(
        "SELECT unnest(setconfig) FROM pg_db_role_setting WHERE setrole = CAST(:r AS regrole) ORDER BY 1", r=role
    )


def test_a_new_start_removes_the_settings_and_the_password_the_role_gave_itself(monkeypatch, login):
    """Any role can store settings for itself, and they survive a restart: only the init takes them away (E0e)."""
    database = make_url(OWNER_URL).database
    password = engine.url.password
    monkeypatch.setenv("APP_DB_PASSWORD", password)
    try:
        with login.begin() as conn:
            conn.execute(text("SET ROLE aquality_system"))
            conn.execute(text("ALTER ROLE aquality_system SET search_path = intruso"))
        with login.begin() as conn:
            conn.execute(text("ALTER ROLE aquality_app_login SET role = 'aquality_system'"))
            conn.execute(text(f'ALTER ROLE aquality_app_login IN DATABASE "{database}" SET search_path = intruso'))
            conn.execute(text("ALTER ROLE aquality_app_login PASSWORD 'otra-clave-puesta-por-el-rol'"))
        assert len(_stored_settings("aquality_app_login")) == 2
        with pytest.raises(DBAPIError, match="password authentication failed"), login.connect() as conn:
            conn.execute(text("SELECT 1"))
    finally:  # what `init` does on every start
        assert mig.prepare_rls(OWNER_URL)
        assert mig.activate_app_login(OWNER_URL)
    for role in ("aquality_app_login", "aquality_system", "aquality_rls"):
        assert _stored_settings(role) == [], role
    with login.connect() as conn:
        assert conn.execute(text("SELECT current_user")).scalar() == mig.APP_LOGIN
        assert "intruso" not in conn.execute(text("SHOW search_path")).scalar()


# ─── Deployment ─────────────────────────────────────────────────────────────


def _services(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))["services"]


def test_only_postgres_and_init_have_the_password_of_the_owner():
    services = _services("docker-compose.prod.yml")
    assert not [n for n, s in services.items() if "env_file" in s]
    holders = {n for n, s in services.items() if "${POSTGRES_PASSWORD" in str(s.get("environment", {}))}
    assert holders == {"postgres", "init"}
    connected = {
        n: s["environment"]["DATABASE_URL"] for n, s in services.items() if "DATABASE_URL" in s.get("environment", {})
    }
    assert {"api", "beat", "init", "worker-general", "worker-sim", "worker-ml"} <= set(connected)
    for name, url in connected.items():
        assert url.startswith("postgresql://aquality_app_login:${APP_DB_PASSWORD:?"), name
        assert "openssl rand -hex 32" in url and "GUIA_ACTUALIZACION.md, sección 10" in url, name


def test_in_development_only_the_migrations_connect_as_the_owner():
    for name, service in _services("docker-compose.yml").items():
        urls = [v for v in service.get("environment", []) if "DATABASE_URL=" in str(v)]
        if urls:
            owners = [u for u in urls if "POSTGRES_PASSWORD" in u]
            assert bool(owners) == (name == "migraciones"), name


def test_backup_restore_and_rotation_know_the_roles():
    restore = (ROOT / "scripts/restore.sh").read_text(encoding="utf-8")
    for role in ("aquality_system", "aquality_app_login"):
        assert restore.index(f"CREATE ROLE {role} NOLOGIN") < restore.index("exec pg_restore"), role
    for file, action in (
        ("respaldo.sh", "manifiesto"),
        ("restore.sh", "secuencias"),
        ("restore.sh", "post-restauracion"),
    ):
        source = (ROOT / "scripts" / file).read_text(encoding="utf-8")
        assert f"con_dueno python -m scripts.backup {action}" in source, action
    assert "APP_DB_PASSWORD" in (ROOT / ".env.example").read_text(encoding="utf-8")
    rotation = (ROOT / "scripts/rotate-secrets.sh").read_text(encoding="utf-8")
    assert rotation.index("ALTER ROLE aquality_app_login PASSWORD") < rotation.index('mv -f "$ESTADO/env.listo" .env')
