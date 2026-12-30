# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0c: the views of the reports and the read-only role of Grafana.

The figures are checked in a temporary database with two organizations; the permissions, by logging in as
``grafana_bi``, as Grafana does.
"""

from __future__ import annotations

import json
import re
import secrets
import time
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, OperationalError

from alembic import command
from api.core import bi_views, rls
from api.core.connection import build_engine
from api.core.database import engine, task_session
from scripts import migrations as mig
from tests.owner_db import OWNER_URL, owner_session
from tests.test_f09_alembic import temporary_database  # noqa: F401  (fixture)
from tests.test_s0_cleanup import _sqls, _without_macros

ROOT = Path(__file__).resolve().parent.parent

DATA = """
INSERT INTO organizations (id, code, name) VALUES (902, 'e0c-bi-b', 'B');
INSERT INTO networks (id, code, name, is_active, population, organization_id) VALUES
    (901, 'con_poblacion', 'Con población', TRUE, 2000, 1),
    (902, 'sin_poblacion', 'Sin población', TRUE, NULL, 902),
    (903, 'vacia', 'Vacía', TRUE, 2000, 1),
    (904, 'inactiva', 'Inactiva', FALSE, 2000, 1);
INSERT INTO nodes (id, network_id, type, geom)
    SELECT n, r, CASE WHEN n = 'E' THEN 'reservoir' ELSE 'junction' END, ST_SetSRID(ST_MakePoint(-75, 8), 4326)
      FROM unnest(ARRAY['A', 'B', 'E']) n, unnest(ARRAY[901, 902, 904]) r;
INSERT INTO simulation_results (network_id, node_id, timestamp, pressure)
    SELECT r, v.node, (current_date - 2 + v.hour) AT TIME ZONE 'America/Bogota', v.pressure
      FROM unnest(ARRAY[901, 902, 904]) r,
           (VALUES ('A', time '00:30', 4), ('A', time '23:30', 40), ('B', time '23:30', 30), ('E', time '23:30', 0))
               AS v(node, hour, pressure);
INSERT INTO water_balance (network_id, timestamp, inflow_ls, billed_flow_ls, nrw_pct, nrw_source) VALUES
    (901, now() - interval '3 days', 10, 7, 30, 'macromedicion'), (902, now() - interval '3 days', 10, 5, 50, 'macromedicion'),
    (901, now() - interval '3 days', 10, 1, 90, NULL),  -- of the model: it does not count
    (901, now() - interval '200 days', 10, 1, 90, 'macromedicion');
INSERT INTO quality_results (network_id, node_id, timestamp, residual_chlorine, is_compliant)
    SELECT 901, 'A', date_trunc('week', now() - interval '14 days') + interval '2 days' + h * interval '1 hour', 0.5, ok
      FROM (VALUES (1, TRUE), (2, TRUE), (3, FALSE), (4, NULL)) q(h, ok);
INSERT INTO alerts (network_id, type, severity, description, created_at, acknowledged_at) VALUES
    (901, 'presion_baja', 'alta', 'x', now() - interval '1 minute', now()),
    (901, 'presion_baja', 'alta', 'x', now() - interval '1 minute', NULL);
INSERT INTO pipes (id, network_id, type, length_m, past_breaks, geom)
    SELECT id, r, t, 500, b, ST_SetSRID(ST_MakeLine(ST_MakePoint(-75, 8), ST_MakePoint(-75.1, 8)), 4326)
      FROM (VALUES ('P1', 901, 'pipe', 2), ('P2', 901, 'pipe', 0), ('V1', 901, 'valve', 0), ('P1', 902, 'pipe', 0))
               p(id, r, t, b)
"""


def _run(url: str, *statements: str) -> None:
    owner = build_engine(url)
    with owner.begin() as conn:
        for s in statements:
            conn.execute(text(s.replace(":", r"\:")))
    owner.dispose()


def _rows(url: str, sql: str) -> list[dict]:
    owner = build_engine(url)
    with owner.connect() as conn:
        rows = [dict(r) for r in conn.execute(text(sql.replace("::", r"\:\:"))).mappings()]
    owner.dispose()
    return rows


@pytest.fixture
def reports(temporary_database):  # noqa: F811
    """New database at head, with the data of two organizations and the views refreshed as in production."""
    url = temporary_database()
    command.upgrade(mig.configuration(url), "head")
    _run(url, *DATA.split(";\n"))
    _run(url, *[f"REFRESH MATERIALIZED VIEW CONCURRENTLY {v}" for v in bi_views.BI_VIEWS])
    return url


class TestFigures:
    def test_pressure_only_counts_junctions_and_days_of_colombia(self, reports):
        rows = _rows(
            reports,
            """SELECT network_id, organization_id, day = current_date - 2 AS that_day, simulated_junctions AS junctions,
                      minimum_pressure_mwc AS lowest, required_pressure_mwc IS NULL AS no_rule, low_pressure_junctions AS low
                 FROM mv_network_pressure_daily ORDER BY 1""",
        )
        # 00:30 and 23:30 are the same day in Colombia; the reservoir at 0 is not a low pressure
        common = {"that_day": True, "junctions": 2, "lowest": 4}
        assert rows == [
            {"network_id": 901, "organization_id": 1, **common, "no_rule": False, "low": 1},
            {"network_id": 902, "organization_id": 902, **common, "no_rule": True, "low": None},
        ]

    def test_water_balance_of_the_last_90_days(self, reports):
        rows = _rows(reports, "SELECT network_id, average_nrw_pct::int AS pct FROM mv_network_nrw_daily ORDER BY 1")
        assert rows == [{"network_id": 901, "pct": 30}, {"network_id": 902, "pct": 50}]

    def test_quality_leaves_out_what_was_not_evaluated(self, reports):
        rows = _rows(
            reports,
            "SELECT evaluated_results AS n, non_compliant_results AS bad, non_compliant_pct::text AS pct"
            " FROM mv_water_quality_weekly",
        )
        assert rows == [{"n": 3, "bad": 1, "pct": "33.33"}]

    def test_alerts(self, reports):
        rows = _rows(reports, "SELECT total_alerts AS n, acknowledged_alerts AS seen FROM mv_alerts_weekly")
        assert rows == [{"n": 2, "seen": 1}]

    def test_without_recorded_breaks_there_is_no_figure(self, reports):
        rows = _rows(
            reports,
            "SELECT network_id AS n, total_pipes AS pipes, pipes_with_breaks AS broken, recorded_breaks AS breaks"
            " FROM mv_network_pipes ORDER BY 1",
        )
        assert [r for r in rows if r["n"] in (901, 902)] == [
            {"n": 901, "pipes": 2, "broken": 1, "breaks": 2},
            {"n": 902, "pipes": 1, "broken": None, "breaks": None},
        ]

    def test_an_empty_or_inactive_network_has_no_rows(self, reports):
        for view in bi_views.BI_VIEWS:
            assert _rows(reports, f"SELECT 1 AS x FROM {view} WHERE network_id IN (903, 904)") == []  # noqa: S608

    def test_no_invented_index(self):
        """R-PRI-05: no IRCA and no risk score, in the views and in the dashboards."""
        for file in (ROOT / "grafana/provisioning/dashboards").glob("*/*.json"):
            for panel in json.loads(file.read_text(encoding="utf-8"))["panels"]:
                named = json.dumps([panel.get("title"), panel.get("targets")], ensure_ascii=False)
                assert not re.search(r"irca|riesgo|risk|score", named, re.I), f"{file.name}: {panel['title']}"
                if panel["type"] != "row":
                    assert panel["fieldConfig"]["defaults"]["noValue"] == "Sin datos", panel["title"]


class TestRefresh:
    def test_the_hourly_task_refreshes_the_six_views(self):
        from api.tasks.bi_refresh_tasks import refresh_bi_views
        from core.celery_app import SYSTEM_TASKS, celery_app

        with engine.connect() as conn:
            existing = set(conn.execute(text("SELECT matviewname FROM pg_matviews")).scalars())
        assert existing == set(bi_views.BI_VIEWS)
        assert refresh_bi_views() == "6 vistas de reportes refrescadas"
        entry = celery_app.conf.beat_schedule["refresh-bi-views"]
        assert entry["task"] == refresh_bi_views.name and entry["schedule"].minute == {30}
        assert refresh_bi_views.name in SYSTEM_TASKS

    def test_it_also_works_from_the_context_of_an_organization(self):
        with rls.context(rls.for_organization(1)):
            assert bi_views.refresh() == []

    def test_a_view_that_fails_does_not_stop_the_others_and_is_reported(self, monkeypatch):
        from api.tasks.bi_refresh_tasks import refresh_bi_views

        monkeypatch.setattr(bi_views, "BI_VIEWS", ("mv_no_existe", "mv_network_pipes"))
        assert bi_views.refresh() == ["mv_no_existe"]
        with pytest.raises(RuntimeError, match="mv_no_existe"):
            refresh_bi_views()


# ─── The role of Grafana ────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def grafana():
    """Connections as ``grafana_bi`` with its own password; at the end the role cannot log in again."""
    owner_url = make_url(OWNER_URL)
    password = secrets.token_hex(32)
    with pytest.MonkeyPatch.context() as env:
        env.setenv("GRAFANA_BI_PASSWORD", password)
        assert mig.activate_bi_role(owner_url.render_as_string(hide_password=False))
    url = owner_url.set(username="grafana_bi", password=password).render_as_string(hide_password=False)
    reader = build_engine(url)
    yield reader
    reader.dispose()
    with owner_session() as db:
        db.execute(text("ALTER ROLE grafana_bi NOLOGIN PASSWORD NULL"))


class TestRole:
    def test_it_is_not_the_owner_and_is_limited(self, grafana):
        with grafana.connect() as conn:
            assert conn.execute(text("SELECT session_user")).scalar() == "grafana_bi"
            assert conn.execute(text("SHOW statement_timeout")).scalar() == "5s"
            assert conn.execute(text("SHOW default_transaction_read_only")).scalar() == "on"
            role = conn.execute(
                text("""SELECT rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication
                               OR EXISTS (SELECT 1 FROM pg_auth_members WHERE member = r.oid)
                          FROM pg_roles r WHERE rolname = 'grafana_bi'""")
            ).scalar()
            assert role is False

    def test_it_runs_every_query_of_the_dashboards(self, grafana):
        done = 0
        for file in sorted((ROOT / "grafana/provisioning/dashboards").glob("*/*.json")):
            dashboard = json.loads(file.read_text(encoding="utf-8"))
            queries = [*_sqls(dashboard), *(v["query"] for v in dashboard["templating"]["list"])]
            for sql in queries:
                with grafana.connect() as conn:
                    conn.execute(text(_without_macros(sql).replace(":", r"\:"))).all()
                done += 1
        assert done >= 20

    def test_a_query_is_cut_at_five_seconds(self, grafana):
        started = time.monotonic()
        with grafana.connect() as conn, pytest.raises(OperationalError, match="statement timeout"):
            conn.execute(text("SELECT pg_sleep(20)"))
        assert 4.5 < time.monotonic() - started < 8

    @pytest.mark.parametrize(
        "sql",
        [
            "UPDATE networks SET name = name",
            "DELETE FROM alerts",
            "INSERT INTO nodes (id, network_id, type) VALUES ('x', 1, 'junction')",
            "TRUNCATE simulation_results",
            "REFRESH MATERIALIZED VIEW mv_network_pipes",
            "CREATE TABLE prueba_grafana (x int)",
            "DROP MATERIALIZED VIEW mv_network_pipes",
            "SELECT aq_grant_bi()",
            "SET ROLE aquality_rls",
        ],
    )
    def test_it_cannot_write(self, grafana, sql):
        with grafana.connect() as conn:
            conn.execute(text("SET TRANSACTION READ WRITE"))  # the default is not what protects
            with pytest.raises(DBAPIError, match="permission denied|must be owner"):
                conn.execute(text(sql))

    def test_it_only_reads_the_views_and_four_tables(self, grafana):
        with grafana.connect() as conn:
            readable = set(
                conn.execute(
                    text("""
                SELECT c.relname FROM pg_class c
                 WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
                   AND has_any_column_privilege(c.oid, 'SELECT')
                   AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = c.oid AND d.deptype = 'e')
            """)
                ).scalars()
            )
            assert readable == {*bi_views.BI_VIEWS, "networks", "nodes", "simulation_results", "alerts"}
        for sql in (
            "SELECT * FROM users",
            "SELECT hashed_password FROM users",
            "SELECT token_sha256 FROM service_accounts",
            "SELECT * FROM access_logs",
            "SELECT * FROM organizations",
            "SELECT acknowledged_by FROM alerts",
            "SELECT * FROM networks",
        ):
            with grafana.connect() as conn, pytest.raises(DBAPIError, match="permission denied"):
                conn.execute(text(sql))
        with grafana.connect() as conn:
            assert conn.execute(text("SELECT COUNT(is_demo) FROM networks")).scalar() >= 0
        for file in sorted((ROOT / "grafana/provisioning/dashboards").glob("*/*.json")):
            text_json = file.read_text(encoding="utf-8")
            assert "is_demo" in text_json and "DEMOSTRACIÓN" in text_json, file.name

    def test_a_new_start_takes_back_what_was_granted_by_hand(self, grafana):
        with owner_session() as db:
            db.execute(text("GRANT SELECT ON users TO grafana_bi"))
        assert mig.prepare_bi(OWNER_URL)
        with grafana.connect() as conn, pytest.raises(DBAPIError, match="permission denied"):
            conn.execute(text("SELECT 1 FROM users"))

    def test_a_new_start_puts_back_its_limits(self, grafana):
        """The role can store settings for itself, and one per database wins over the ones of aq_grant_bi() (E0e)."""
        limits = ("SHOW statement_timeout", "SHOW default_transaction_read_only")
        database = make_url(OWNER_URL).database
        try:
            with grafana.begin() as conn:
                conn.execute(text("SET TRANSACTION READ WRITE"))
                for scope in ("", f'IN DATABASE "{database}"'):
                    conn.execute(text(f"ALTER ROLE grafana_bi {scope} SET statement_timeout = 0"))
                    conn.execute(text(f"ALTER ROLE grafana_bi {scope} SET default_transaction_read_only = off"))
            grafana.dispose()
            with grafana.connect() as conn:
                assert [conn.execute(text(q)).scalar() for q in limits] == ["0", "off"]
        finally:  # what `init` does on every start
            assert mig.prepare_bi(OWNER_URL)
            grafana.dispose()
        with grafana.connect() as conn:
            assert [conn.execute(text(q)).scalar() for q in limits] == ["5s", "on"]

    def test_the_application_cannot_read_a_view(self):
        with (
            rls.context(rls.for_organization(1)),
            pytest.raises(DBAPIError, match="permission denied"),
            task_session() as db,
        ):
            db.execute(text("SELECT * FROM mv_network_pipes"))

    @pytest.mark.parametrize("password", ["corta", "GENERAR_CON_OPENSSL_RAND_HEX_32", "la-misma-que-la-del-dueno"])
    def test_a_bad_password_stops_the_start_and_says_what_to_do(self, monkeypatch, password):
        url = make_url(OWNER_URL).set(password="la-misma-que-la-del-dueno")
        monkeypatch.setenv("GRAFANA_BI_PASSWORD", password)
        with pytest.raises(SystemExit, match="GRAFANA_BI_PASSWORD") as failure:
            mig.activate_bi_role(url.render_as_string(hide_password=False))
        assert password not in str(failure.value)

    def test_without_the_variable_nothing_changes(self, monkeypatch):
        monkeypatch.delenv("GRAFANA_BI_PASSWORD", raising=False)
        assert mig.activate_bi_role(OWNER_URL) is False


class TestDeployment:
    def test_every_source_of_grafana_uses_the_read_only_role(self):
        sources = [
            source
            for file in (ROOT / "grafana/provisioning/datasources").iterdir()
            for source in yaml.safe_load(file.read_text(encoding="utf-8"))["datasources"]
        ]
        assert len(sources) == 3
        for s in sources:
            assert s["user"] == "grafana_bi", s["name"]
            assert s["secureJsonData"] == {"password": "${GRAFANA_BI_PASSWORD}"}, s["name"]
            assert s["editable"] is False, s["name"]
        uids = {s.get("uid") for s in sources}
        for file in (ROOT / "grafana/provisioning/dashboards").glob("*/*.json"):
            used = set(re.findall(r'"type": "postgres",\s*"uid": "([^"]+)"', file.read_text(encoding="utf-8")))
            assert used and used <= uids, file.name

    @pytest.mark.parametrize("compose", ["docker-compose.prod.yml", "docker-compose.yml"])
    def test_grafana_does_not_get_the_password_of_the_owner(self, compose):
        grafana = yaml.safe_load((ROOT / compose).read_text(encoding="utf-8"))["services"]["grafana"]
        assert "env_file" not in grafana
        assert "POSTGRES_PASSWORD" not in json.dumps(grafana)
        assert "GRAFANA_BI_PASSWORD" in grafana["environment"]

    def test_if_the_variable_is_missing_compose_says_what_to_add(self):
        services = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        for name in ("init", "grafana"):
            value = services[name]["environment"]["GRAFANA_BI_PASSWORD"]
            assert value.startswith("${GRAFANA_BI_PASSWORD:?"), name
            assert "openssl rand -hex 32" in value and "GUIA_ACTUALIZACION.md, sección 9" in value, name

    def test_example_ci_rotation_and_restore_know_it(self):
        for path in (".env.example", ".github/workflows/ci.yml", "scripts/rotate-secrets.sh"):
            assert "GRAFANA_BI_PASSWORD" in (ROOT / path).read_text(encoding="utf-8"), path
        assert "CREATE ROLE grafana_bi" in (ROOT / "scripts/restore.sh").read_text(encoding="utf-8")
