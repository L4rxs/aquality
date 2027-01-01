"""
F13: organizations, municipio → red renaming and isolation by Row-Level Security.

A fictitious organization B is created (mark ``ZQXB`` in names and ids) with networks, nodes, links,
alerts, scenarios, reports, tasks, audits, visit plans, commands, documents and imports. A user of
organization A (the initial one, that of the users of the other tests) cannot read, list, modify or ask
for tiles, reports, models or objects of B: not through the API (tiles included, see also
``test_e0b_tiles.py``), nor through Celery tasks.

No passwords in the code: the test users enter with sessions opened directly (``tests.auth_util``) and
their password, which nobody uses, is random or that of ``PRUEBA_F13_CLAVE`` if it is set.

Organization B is deleted when the module ends: with two organizations, a row inserted without a context
or a parent row no longer knows which one it belongs to (``aq_org_unica``), and the other tests prepare
data that way.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from api.core import rls
from api.core.database import SessionLocal
from api.core.security import hash_password
from core.config import settings
from tests.access_log_util import delete_organization_logs
from tests.auth_util import token_for
from tests.owner_db import engine as owner_engine
from tests.owner_db import owner_sql
from tests.schema_names import english_row

ROOT = Path(__file__).resolve().parent.parent
BRAND = "ZQXB"
ORG_A = 1


def _h(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _hex(seed: str) -> str:
    return hashlib.sha256(f"{BRAND}-{seed}-{uuid.uuid4()}".encode()).hexdigest()


# ─── Data of organization B ─────────────────────────────────────────────────


def _tables_with(db, column: str) -> list[str]:
    return list(
        db.execute(
            text("""
            SELECT c.relname FROM pg_class c
              JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = :col AND NOT a.attisdropped
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND NOT c.relispartition
             ORDER BY 1
        """),
            {"col": column},
        ).scalars()
    )


def _delete_organization(org: int) -> None:
    """Deletes everything of the organization (several passes: the order of the FKs is not known)."""
    with Session(owner_engine) as db:
        networks = list(db.execute(text("SELECT id FROM networks WHERE organization_id = :o"), {"o": org}).scalars())
        users = list(db.execute(text("SELECT id FROM users WHERE organization_id = :o"), {"o": org}).scalars())
        sql_statements = [
            f"DELETE FROM {t} WHERE network_id = ANY(:r)" for t in _tables_with(db, "network_id") if t != "networks"
        ]
        sql_statements += [
            f"DELETE FROM {t} WHERE organization_id = :o"
            for t in _tables_with(db, "organization_id")
            if t not in ("networks", "users", "access_logs")
        ]
        sql_statements += [
            "DELETE FROM user_networks WHERE user_id = ANY(:u)",
            "DELETE FROM networks WHERE organization_id = :o",
            "DELETE FROM users WHERE organization_id = :o",
            "DELETE FROM organizations WHERE id = :o",
        ]
        delete_organization_logs(org)  # immutable: only the owner of the database can (E0a)
        pending = sql_statements
        for _ in range(8):
            failed_items = []
            for s in pending:
                try:
                    with db.begin_nested():
                        db.execute(text(s), {"o": org, "r": networks, "u": users})
                except DBAPIError:
                    failed_items.append(s)
            pending = failed_items
            if not pending:
                break
        db.commit()
        assert not pending, f"No se pudo limpiar la organización de prueba: {pending}"
        assert db.execute(text("SELECT count(*) FROM organizations")).scalar() == 1


def _fingerprint_b(db, org: int, networks: list[int]) -> dict[str, str | None]:
    """Picture of every row of B (to see that nothing A did changed them)."""
    photo: dict[str, str | None] = {}
    for t in _tables_with(db, "organization_id"):
        if t in ("access_logs", "agent_ledger_heads"):
            continue
        photo[t] = db.execute(
            text(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {t} x WHERE organization_id = :o"),  # noqa: S608
            {"o": org},
        ).scalar()
    for t in _tables_with(db, "network_id"):
        if t not in photo:
            photo[t] = db.execute(
                text(f"SELECT md5(string_agg(x::text, '|' ORDER BY x::text)) FROM {t} x WHERE network_id = ANY(:r)"),  # noqa: S608
                {"r": networks},
            ).scalar()
    return photo


@pytest.fixture(scope="module")
def org_b(client, admin_token):
    """Organization B with fictitious data; A is the initial organization (that of the test admin)."""
    # The users of A used by these tests are created before there are two organizations
    key = os.getenv("PRUEBA_F13_CLAVE") or secrets.token_urlsafe(24)
    with SessionLocal() as db:
        leftovers = db.execute(text("SELECT id FROM organizations WHERE code = 'prueba-f13-b'")).scalar()
    if leftovers:
        _delete_organization(int(leftovers))
    org = owner_sql(
        "INSERT INTO organizations (code, name, nit) VALUES ('prueba-f13-b', :n, '900000000-0') RETURNING id",
        n=f"{BRAND} Organización ficticia",
    )[0].id
    with SessionLocal() as db:
        admin_role = db.execute(text("SELECT id FROM roles WHERE name = 'admin'")).scalar_one()
        users = {}
        for name in ("f13_admin_b", "f13_limitado_b"):
            users[name] = db.execute(
                text("""
                INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active, organization_id)
                VALUES (:r, :u, :e, :n, :h, TRUE, :o) RETURNING id
            """),
                {
                    "r": admin_role,
                    "u": name,
                    "e": f"{name}@prueba.invalid",
                    "n": f"{BRAND} {name}",
                    "h": hash_password(key),
                    "o": org,
                },
            ).scalar_one()
        name_a = db.execute(
            text("SELECT name FROM networks WHERE organization_id = :a ORDER BY id"), {"a": ORG_A}
        ).scalar()
        network1 = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active, organization_id)
            VALUES ('zqxb_red_b', :n, TRUE, :o) RETURNING id
        """),
            {"n": f"{BRAND} Red ficticia B", "o": org},
        ).scalar_one()
        # D-F11-4: the same visible name as a network of A is allowed in another organization
        network2 = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active, organization_id)
            VALUES ('zqxb_red_b2', :n, TRUE, :o) RETURNING id
        """),
            {"n": name_a, "o": org},
        ).scalar_one()
        for network, suffix, lon in ((network1, "", -75.8000), (network2, "-R2", -75.8010)):
            db.execute(
                text("""
                INSERT INTO nodes (id, network_id, type, elevation, description, geom, is_active) VALUES
                    (:n1, :r, 'junction', 15, :d, ST_SetSRID(ST_MakePoint(:lon, 8.8850), 4326), TRUE),
                    (:n2, :r, 'junction', 14, :d, ST_SetSRID(ST_MakePoint(:lon + 0.0005, 8.8852), 4326), TRUE)
            """),
                {"n1": f"QB-N1{suffix}", "n2": f"QB-N2{suffix}", "r": network, "lon": lon, "d": f"{BRAND} nodo"},
            )
            db.execute(
                text("""
                INSERT INTO pipes (id, network_id, start_node, end_node, length_m, diameter_mm, geom, is_active)
                VALUES (:p, :r, :n1, :n2, 55, 200,
                        ST_SetSRID(ST_MakeLine(ST_MakePoint(:lon, 8.8850), ST_MakePoint(:lon + 0.0005, 8.8852)), 4326),
                        TRUE)
            """),
                {
                    "p": f"QB-P1{suffix}",
                    "r": network,
                    "n1": f"QB-N1{suffix}",
                    "n2": f"QB-N2{suffix}",
                    "lon": lon,
                },
            )
        ub = users["f13_admin_b"]
        ids = {"org": org, "red": network1, "red2": network2, "usuario": ub, "limitado": users["f13_limitado_b"]}
        ids["alerta"] = db.execute(
            text("""
            INSERT INTO alerts (network_id, node_id, type, severity, description, is_active, organization_id)
            VALUES (:r, :n, 'presion_baja', 'alta', :d, TRUE, :o) RETURNING id
        """),
            {"r": network1, "n": "QB-N1", "d": f"{BRAND} alerta ficticia", "o": org},
        ).scalar_one()
        ids["escenario"] = db.execute(
            text("""
            INSERT INTO scenarios (network_id, name, description, created_by, organization_id)
            VALUES (:r, :n, :n, :u, :o) RETURNING id
        """),
            {"r": network1, "n": f"{BRAND} escenario", "u": ub, "o": org},
        ).scalar_one()
        ids["reporte"] = db.execute(
            text("""
            INSERT INTO generated_reports (network_id, period_start, period_end, file_path, organization_id,
                                            indicators_snapshot)
            VALUES (:r, '2026-01-01', '2026-01-07', :ruta, :o, CAST(:i AS JSONB)) RETURNING id
        """),
            {"r": network1, "ruta": f"obj:org/{org}/reportes/zqxb.pdf", "o": org, "i": f'{{"marca": "{BRAND}"}}'},
        ).scalar_one()
        ids["tarea"] = f"zqxb-{uuid.uuid4()}"
        db.execute(
            text("""
            INSERT INTO async_tasks (id, task_type, reference_id, network_id, status, result, organization_id)
            VALUES (:i, 'prueba_f13', 0, :r, 'SUCCESS', CAST(:res AS JSONB), :o)
        """),
            {"i": ids["tarea"], "r": network1, "res": f'{{"brand": "{BRAND}"}}', "o": org},
        )
        ids["proyecto"] = db.execute(
            text("""
            INSERT INTO audit_projects (name, type, target_network_id, file_name, file_sha256, file_path,
                source_crs, detected_crs, diagnosis, network_geojson, created_by, organization_id)
            VALUES (:n, 'diseno_nuevo', :r, 'zqxb.inp', :sha, :ruta, 'EPSG:9377', TRUE, '{}', '{}', :u, :o)
            RETURNING id
        """),
            {
                "n": f"{BRAND} proyecto",
                "r": network1,
                "sha": _hex("proyecto"),
                "ruta": f"obj:org/{org}/auditoria/zqxb.inp",
                "u": ub,
                "o": org,
            },
        ).scalar_one()
        ids["huella_dictamen"] = _hex("dictamen")
        ids["corrida"] = db.execute(
            text("""
            INSERT INTO audit_runs (project_id, status, fingerprint_sha256, completed_at, organization_id)
            VALUES (:p, 'completado', :h, NOW(), :o) RETURNING id
        """),
            {"p": ids["proyecto"], "h": ids["huella_dictamen"], "o": org},
        ).scalar_one()
        ids["plan"] = db.execute(
            text("""
            INSERT INTO visit_plans (network_id, name, visit_date, created_by)
            VALUES (:r, :n, NOW() + INTERVAL '1 day', :u) RETURNING id
        """),
            {"r": network1, "n": f"{BRAND} plan de visita", "u": ub},
        ).scalar_one()
        ids["comando"] = db.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, user_id, network_id)
            VALUES (:v, 'closed', :u, :r) RETURNING id
        """),
            {"v": "QB-V1", "u": ub, "r": network1},
        ).scalar_one()
        ids["documento"] = db.execute(
            text("""
            INSERT INTO signed_documents (type, reference_id, title, content_hash, render_data,
                                             base_pdf_path, base_pdf_sha256, organization_id)
            VALUES ('reporte_regulatorio', :ref, :t, :h, CAST(:d AS JSONB), :ruta, :sha, :o) RETURNING id
        """),
            {
                "ref": ids["reporte"],
                "t": f"{BRAND} documento",
                "h": _hex("contenido"),
                "d": f'{{"marca": "{BRAND}"}}',
                "ruta": f"obj:org/{org}/documentos/zqxb.pdf",
                "sha": _hex("pdf"),
                "o": org,
            },
        ).scalar_one()
        ids["importacion"] = db.execute(
            text("""
            INSERT INTO network_imports (user_id, file_name, sha256, content, report, status, organization_id)
            VALUES (:u, 'zqxb.inp', :sha, :c, CAST(:i AS JSONB), 'pendiente', :o) RETURNING id
        """),
            {
                "u": ub,
                "sha": _hex("importacion"),
                "c": f"; {BRAND}\n".encode(),
                "i": f'{{"marca": "{BRAND}", "apto": true}}',
                "o": org,
            },
        ).scalar_one()
        ids["zona"] = db.execute(
            text("INSERT INTO flow_zones (network_id, name, created_by) VALUES (:r, :n, :u) RETURNING id"),
            {"r": network1, "n": f"{BRAND} tramo", "u": ub},
        ).scalar_one()
        db.execute(
            text("""
            INSERT INTO flow_zone_meters (zone_id, network_id, node_id, pipe_id, direction)
            VALUES (:z, :r, 'QB-N1', 'QB-P1', 'in')
        """),
            {"z": ids["zona"], "r": network1},
        )
        db.execute(
            text("INSERT INTO user_networks (user_id, network_id) VALUES (:u, :r)"),
            {"u": users["f13_limitado_b"], "r": network1},
        )
        db.commit()
    ns = SimpleNamespace(
        **ids,
        token=token_for("f13_admin_b"),
        limited_token=token_for("f13_limitado_b"),
        token_a=admin_token,
        name_a=name_a,
    )
    try:
        yield ns
    finally:
        _delete_organization(org)
        rls.initial_organization.cache_clear()


# ─── Esquema ────────────────────────────────────────────────────────────────


class TestSchema:
    def test_every_table_with_organization_data_has_rls(self, db):
        """Cross-cutting: any table with network_id or organization_id (future ones too) has RLS."""
        rows = db.execute(
            text("""
            SELECT c.relname, c.relrowsecurity, c.relispartition,
                   (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) AS politicas,
                   has_table_privilege('aquality_rls', c.oid, 'SELECT') AS reading
              FROM pg_class c
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p')
               AND (c.relname IN ('networks', 'organizations', 'user_networks')
                    OR EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND NOT a.attisdropped
                                AND a.attname IN ('network_id', 'organization_id', 'target_network_id')))
        """)
        ).all()
        assert len(rows) > 40
        without_rls = [f.relname for f in rows if not f.relrowsecurity]
        assert not without_rls, f"Tablas con datos de organización sin RLS: {without_rls}"
        without_policy = [f.relname for f in rows if not f.relispartition and f.politicas == 0]
        assert not without_policy, f"Tablas con RLS pero sin política (nadie vería nada): {without_policy}"
        # Partitions are not queried directly (they would skip the parent's policy)
        open_partitions = [f.relname for f in rows if f.relispartition and f.reading]
        assert not open_partitions, open_partitions

    def test_the_views_use_the_permissions_of_whoever_queries(self, db):
        without_invoker = db.execute(
            text("""
            SELECT c.relname FROM pg_class c
             WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'v'
               AND c.relname NOT IN ('geometry_columns', 'geography_columns')
               AND NOT coalesce('security_invoker=true' = ANY (c.reloptions), false)
        """)
        ).scalars()
        assert list(without_invoker) == []

    def test_no_materialized_view_is_readable_by_the_application(self, db):
        """E0c: a materialized view has neither RLS nor security_invoker; it would show every organization."""
        owner_sql("SELECT aq_grant_rls()")  # what `init` does on every start gives nothing back
        views = db.execute(
            text("""
            SELECT c.relname, has_any_column_privilege('aquality_rls', c.oid, 'SELECT, INSERT, UPDATE') AS open
              FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'm'
        """)
        ).all()
        assert len(views) == 6
        assert [v.relname for v in views if v.open] == []

    def test_role_without_bypass_or_login_and_without_write_on_organizations(self, db):
        role = db.execute(
            text("SELECT rolbypassrls, rolcanlogin, rolsuper FROM pg_roles WHERE rolname = 'aquality_rls'")
        ).one()
        assert tuple(role) == (False, False, False)
        for permission in ("INSERT", "UPDATE", "DELETE"):
            assert not db.execute(
                text("SELECT has_table_privilege('aquality_rls', 'organizations', :p)"), {"p": permission}
            ).scalar()

    def test_closed_context_sees_nothing(self):
        with rls.context(rls.CLOSED), SessionLocal() as s:
            assert s.execute(text("SELECT count(*) FROM networks")).scalar() == 0
            assert s.execute(text("SELECT count(*) FROM nodes")).scalar() == 0
            assert s.execute(text("SELECT count(*) FROM users")).scalar() == 0
            with pytest.raises(DBAPIError):
                s.execute(text("INSERT INTO organizations (code, name) VALUES ('x', 'x')"))

    def test_the_context_does_not_leak_between_transactions(self):
        """set_config(..., true): when the connection goes back to the pool, the role and the organization are lost."""
        with rls.context(rls.for_organization(ORG_A)), SessionLocal() as s:
            assert s.execute(text("SELECT current_user")).scalar() == "aquality_rls"
            s.commit()
            assert s.execute(text("SELECT current_setting('app.org_id', true)")).scalar() == "1"
        with rls.context(rls.SYSTEM), SessionLocal() as s:
            assert s.execute(text("SELECT current_user")).scalar() != "aquality_rls"
            assert s.execute(text("SELECT coalesce(current_setting('app.org_id', true), '')")).scalar() == ""


# ─── API ────────────────────────────────────────────────────────────────────


def _path_values(b) -> dict[str, str]:
    return {
        "network_id": str(b.red),
        "sim_id": "2147483000",
        "node_id": "QB-N1",
        "alert_id": str(b.alerta),
        "profile_id": "2147483000",
        "doc_id": str(b.documento),
        "calibration_id": "2147483000",
        "scenario_id": str(b.escenario),
        "report_id": str(b.reporte),
        "task_id": b.tarea,
        "command_id": str(b.comando),
        "import_id": str(b.importacion),
        "pid": str(b.proyecto),
        "run_id": str(b.corrida),
        "plan_id": str(b.plan),
        "endorsement_id": "2147483000",
        "user_id": str(b.usuario),
        "valve_id": "QB-V1",
        "point_id": "2147483000",
        "link_id": "2147483000",
        "zone_id": str(b.zona),
    }


def _paths(client, methods: set[str], with_parameters: bool) -> list[tuple[str, str]]:
    schema = client.app.openapi()
    output = []
    for path, ops in schema["paths"].items():
        for method in ops:
            if method.upper() not in methods or ("{" in path) != with_parameters:
                continue
            if (
                path.startswith(("/api/v1/audits/verify", "/api/v1/auditoria/verificar"))
                or path == "/api/v1/audits/rules/{code}"
            ):
                continue  # public verification (below) and global rule catalogue
            output.append((method.upper(), path))
    return output


def _query_b(b) -> dict[str, str]:
    return {
        "network_id": str(b.red),
        "network_code": "zqxb_red_b",
        "node_id": "QB-N1",
        "network": str(b.red),
    }


class TestApi:
    @pytest.fixture(autouse=True)
    def _assistant_on(self, monkeypatch):
        """Turned off it answers 503 to everybody: here its routes must be tested too (E3a)."""
        monkeypatch.setattr(settings, "assistant_enabled", True)

    def test_b_sees_its_own_data(self, client, org_b):
        """Positive control: the mark shows when the user is from B (the negative tests look for it)."""
        networks = client.get("/api/v1/networks/", headers=_h(org_b.token)).json()
        assert {r["id"] for r in networks} == {org_b.red, org_b.red2}
        r = client.get(f"/api/v1/alerts/{org_b.alerta}", headers=_h(org_b.token))
        assert r.status_code == 200 and BRAND in r.text
        r = client.get(f"/api/v1/scenarios/{org_b.escenario}", headers=_h(org_b.token))
        assert r.status_code == 200 and BRAND in r.text
        me = client.get("/api/v1/auth/me", headers=_h(org_b.token)).json()
        assert me["organization_id"] == org_b.org and BRAND in me["organization_name"]

    def test_a_does_not_list_the_networks_of_b(self, client, org_b):
        networks = client.get("/api/v1/networks/", headers=_h(org_b.token_a)).json()
        ids = {r["id"] for r in networks}
        assert org_b.red not in ids and org_b.red2 not in ids and networks
        assert client.get(f"/api/v1/networks/{org_b.red}", headers=_h(org_b.token_a)).status_code == 404

    def test_get_with_ids_of_b_everywhere(self, client, org_b):
        """Every GET route with parameters, with the ids of B, as a user of A: nothing of B."""
        values = _path_values(org_b)
        leaks, errors, reviewed = [], [], 0
        for _, path in _paths(client, {"GET"}, with_parameters=True):
            url = re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), "2147483000"), path)
            r = client.get(url, params=_query_b(org_b), headers=_h(org_b.token_a))
            reviewed += 1
            if r.status_code >= 500:
                errors.append((path, r.status_code))
            elif BRAND.encode() in r.content:
                leaks.append((path, r.status_code))
        assert reviewed > 15
        assert not leaks, f"Datos de B visibles para A: {leaks}"
        assert not errors, errors

    def test_lists_with_the_network_of_b_everywhere(self, client, org_b):
        """Every GET route without path parameters, with network_id / network_code of B in the query."""
        leaks, errors = [], []
        for _, path in _paths(client, {"GET"}, with_parameters=False):
            if path.startswith(("/docs", "/redoc", "/openapi")):
                continue
            r = client.get(path, params=_query_b(org_b), headers=_h(org_b.token_a))
            if r.status_code >= 500:
                errors.append((path, r.status_code))
            elif BRAND.encode() in r.content:
                leaks.append((path, r.status_code))
        assert not leaks, f"Datos de B visibles para A: {leaks}"
        assert not errors, errors

    def test_modifying_resources_of_b_changes_nothing(self, client, org_b, db):
        """PATCH/POST/PUT/DELETE of A on resources of B: rejection, and the rows of B intact."""
        before = _fingerprint_b(db, org_b.org, [org_b.red, org_b.red2])
        db.rollback()
        values = _path_values(org_b)
        accepted, errors = [], []
        for method, path in _paths(client, {"POST", "PUT", "PATCH", "DELETE"}, with_parameters=True):
            url = re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), "2147483000"), path)
            r = client.request(method, url, json={}, params=_query_b(org_b), headers=_h(org_b.token_a))
            if r.status_code >= 500:
                errors.append((method, path, r.status_code))
            elif r.status_code < 400:
                accepted.append((method, path, r.status_code))
        assert not accepted, f"A modificó recursos de B: {accepted}"
        assert not errors, errors
        assert _fingerprint_b(db, org_b.org, [org_b.red, org_b.red2]) == before

    def test_created_network_belongs_to_the_user_organization(self, client, org_b, db):
        r = client.post(
            "/api/v1/networks/",
            json={"code": "zqxb_creada_b", "name": f"{BRAND} creada por B", "is_active": True},
            headers=_h(org_b.token),
        )
        assert r.status_code in (200, 201), r.text
        org = db.execute(text("SELECT organization_id FROM networks WHERE code = 'zqxb_creada_b'")).scalar()
        assert org == org_b.org
        assert client.get(f"/api/v1/networks/{r.json()['id']}", headers=_h(org_b.token_a)).status_code == 404

    def test_list_of_networks_of_the_user(self, client, org_b):
        """user_networks: the limited user only sees the networks of their list."""
        networks = client.get("/api/v1/networks/", headers=_h(org_b.limited_token)).json()
        assert {r["id"] for r in networks} == {org_b.red}
        assert client.get(f"/api/v1/networks/{org_b.red2}", headers=_h(org_b.limited_token)).status_code == 404
        with rls.context(rls.for_organization(org_b.org, org_b.limitado)), SessionLocal() as s:
            nodes = set(s.execute(text("SELECT DISTINCT network_id FROM nodes")).scalars())
        assert nodes == {org_b.red}


class TestNetworkNames:
    """D-F11-4: the visible name is unique inside each organization (ignoring case and spaces)."""

    def test_repeated_name_in_the_same_organization(self, client, org_b):
        r = client.post(
            "/api/v1/networks/",
            json={"code": "zqxb_otro_codigo", "name": f"  {BRAND.lower()} red FICTICIA b ", "is_active": True},
            headers=_h(org_b.token),
        )
        assert r.status_code == 409, r.text

    def test_same_name_in_another_organization(self, db, org_b):
        # Network 2 of B was created with the name of a network of A
        assert db.execute(text("SELECT name FROM networks WHERE id = :r"), {"r": org_b.red2}).scalar() == org_b.name_a

    def test_the_index_guarantees_it_even_if_the_api_is_bypassed(self, org_b):
        with rls.context(rls.for_organization(org_b.org)), SessionLocal() as s, pytest.raises(DBAPIError):
            s.execute(
                text("INSERT INTO networks (code, name) VALUES ('zqxb_indice', :n)"), {"n": f"{BRAND} RED ficticia b"}
            )

    def test_code_is_unique_in_the_platform(self, client, org_b):
        r = client.post(
            "/api/v1/networks/",
            json={"code": "cerete", "name": f"{BRAND} con código de A", "is_active": True},
            headers=_h(org_b.token),
        )
        assert r.status_code == 409, r.text

    def test_suggested_code_sees_those_of_other_organizations(self, org_b):
        from api.services.network_registration import unique_code

        with rls.context(rls.for_organization(ORG_A)), SessionLocal() as s:
            assert unique_code(s, "zqxb_red_b") == "zqxb_red_b_2"  # zqxb_red_b belongs to B and A does not see it


# ─── Celery ─────────────────────────────────────────────────────────────────


class TestCelery:
    def test_the_task_carries_the_context_in_its_headers(self, org_b):
        from core.tracked_task import _attach_context

        headers: dict = {}
        with rls.context(rls.for_organization(org_b.org, org_b.usuario)):
            _attach_context(sender="x", headers=headers)
        assert headers == {"aq_modo": "organizacion", "aq_organizacion_id": org_b.org, "aq_usuario_id": org_b.usuario}
        headers = {}
        with rls.context(rls.CLOSED):
            _attach_context(sender="x", headers=headers)
        assert headers == {}

    def test_task_of_a_on_the_network_of_b_has_no_effect(self, org_b, db):
        from api.tasks.confidence_tasks import recompute_confidence_task

        def confidence_b() -> int:
            return db.execute(
                text("SELECT count(*) FROM node_confidence WHERE network_id = :r"), {"r": org_b.red}
            ).scalar()

        db.execute(text("DELETE FROM node_confidence WHERE network_id = :r"), {"r": org_b.red})
        db.commit()
        from_a = recompute_confidence_task.apply(
            args=[org_b.red],
            kwargs={"with_band": False},
            task_id=f"zqxb-a-{uuid.uuid4()}",
            headers=rls.for_organization(ORG_A).headers(),
        )
        assert from_a.failed() and "no encontrad" in str(from_a.result)
        db.rollback()
        assert confidence_b() == 0
        from_b = recompute_confidence_task.apply(
            args=[org_b.red],
            kwargs={"with_band": False},
            task_id=f"zqxb-b-{uuid.uuid4()}",
            headers=rls.for_organization(org_b.org).headers(),
        )
        assert from_b.successful(), from_b.result
        db.rollback()
        assert confidence_b() == 2

    def test_task_without_headers_in_the_worker_fails_closed(self, org_b):
        from api.tasks.confidence_tasks import recompute_confidence_task

        rls.use_defaults(rls.CLOSED)
        try:
            r = recompute_confidence_task.apply(
                args=[org_b.red], kwargs={"with_band": False}, task_id=f"zqxb-{uuid.uuid4()}"
            )
        finally:
            rls.use_defaults(rls.SYSTEM)
        assert r.failed()

    def test_beat_tasks_run_in_system_mode(self):
        from core.celery_app import SYSTEM_TASKS, celery_app
        from core.tracked_task import task_context

        assert SYSTEM_TASKS
        for name in SYSTEM_TASKS:
            task = celery_app.tasks.get(name)
            if task is not None:
                assert task_context(task) == rls.SYSTEM

    def test_task_status_of_b_is_not_visible_to_a(self, client, org_b):
        r = client.get(f"/api/v1/tasks/{org_b.tarea}", headers=_h(org_b.token_a))
        # Neither the record (RLS) nor what Celery stored in Redis: pending and with no data
        assert r.status_code == 200 and BRAND not in r.text
        assert r.json()["state"] == "PENDING" and r.json()["result"] is None and r.json()["db_status"] is None
        own = client.get(f"/api/v1/tasks/{org_b.tarea}", headers=_h(org_b.token))
        assert own.json()["db_status"] == "SUCCESS" and BRAND in own.text


# ─── Tiles (served by the API since E0b) ────────────────────────────────────


class TestTiles:
    @staticmethod
    def _ask(client, token, uri):
        return client.get(f"/api/v1{uri}", headers=_h(token))

    def test_authorization(self, client, org_b):
        cases = [
            (org_b.token_a, f"/tiles/mvt_network_nodes/15/9000/15000?network={org_b.red}", 403),
            (org_b.token, f"/tiles/mvt_network_nodes/15/9000/15000?network={org_b.red}", 200),
            (org_b.token_a, f"/tiles/mvt_network_pipes/15/9000/15000?org={org_b.org}", 403),
            (org_b.token, f"/tiles/mvt_network_pipes/15/9000/15000?org={org_b.org}", 200),
            (org_b.token_a, f"/tiles/mvt_network_nodes/15/9000/15000?org={ORG_A}", 200),
            # no network or organization, several, or views of every network: never
            (org_b.token, "/tiles/mvt_network_nodes/15/9000/15000", 403),
            (org_b.token, f"/tiles/mvt_network_nodes/15/9000/15000?network={org_b.red}&network={org_b.red2}", 403),
            (org_b.token, "/tiles/mvt_nodes/15/9000/15000", 403),
            (org_b.token, "/tiles/mvt_pipes/15/9000/15000", 403),
            # the limited user does not ask for the view of the whole organization or for networks outside their list
            (org_b.limited_token, f"/tiles/mvt_network_nodes/15/9000/15000?org={org_b.org}", 403),
            (org_b.limited_token, f"/tiles/mvt_network_nodes/15/9000/15000?network={org_b.red2}", 403),
            (org_b.limited_token, f"/tiles/mvt_network_nodes/15/9000/15000?network={org_b.red}", 200),
            # Martin's addresses that did not carry data of any network: they no longer exist
            (org_b.token_a, "/tiles/catalog", 404),
            (org_b.token_a, "/tiles/mvt_network_nodes", 404),
        ]
        for token, uri, expected in cases:
            r = self._ask(client, token, uri)
            assert r.status_code == expected, (uri, r.status_code, r.text)

    def test_without_session_there_are_no_tiles(self, client, org_b):
        assert client.get(f"/api/v1/tiles/mvt_network_nodes/1/1/1?network={org_b.red}").status_code == 401

    def test_the_per_organization_function_does_not_mix_networks(self, db, org_b):
        """What the function returns with ?org= (or ?network=) belongs only to that organization (or network)."""
        import math

        lon, lat, z = -75.8000, 8.8850, 15
        n = 2**z
        x = int((lon + 180) / 360 * n)
        y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)

        def tile_bytes(function: str, query: str) -> bytes:
            return bytes(
                db.execute(
                    text(f"SELECT {function}(:z, :x, :y, CAST(:q AS JSON))"),  # noqa: S608 - nombre fijo
                    {"z": z, "x": x, "y": y, "q": query},
                ).scalar()
                or b""
            )

        for function, mark in (("mvt_network_nodes", b"QB-N1"), ("mvt_network_pipes", b"QB-P1")):
            assert mark in tile_bytes(function, f'{{"network": "{org_b.red}"}}')
            assert mark + b"-R2" not in tile_bytes(function, f'{{"network": "{org_b.red}"}}')
            assert mark + b"-R2" in tile_bytes(function, f'{{"org": "{org_b.org}"}}')
            assert mark not in tile_bytes(function, f'{{"org": "{ORG_A}"}}')


# ─── Object storage and model repository ────────────────────────────────────


class TestStorage:
    def test_objects_separated_by_organization(self, org_b, isolated_storage):
        from api.services import documents

        with rls.context(rls.for_organization(org_b.org)):
            ref_b = documents.save_bytes("reportes/zqxb_prueba.pdf", f"%PDF {BRAND}".encode())
        assert ref_b == f"obj:org/{org_b.org}/reportes/zqxb_prueba.pdf"
        with rls.context(rls.for_organization(ORG_A)):
            with pytest.raises(documents.DocumentNotFound):
                documents.read(ref_b)
            assert not documents.exists(ref_b)
            with pytest.raises(documents.DocumentNotFound):
                documents.local_path(ref_b)
            # Not by writing with B's key either
            with pytest.raises(documents.DocumentNotFound):
                documents.save_bytes(f"org/{org_b.org}/reportes/pisar.pdf", b"x")
            ref_a = documents.save_bytes("reportes/zqxb_de_a.pdf", b"%PDF A")
        with rls.context(rls.for_organization(org_b.org)):
            assert documents.read(ref_b).endswith(BRAND.encode())
            # The keys from before F13 (no prefix) belong to the initial organization
            with pytest.raises(documents.DocumentNotFound):
                documents.read("obj:reportes/anterior_a_f13.pdf")
            with pytest.raises(documents.DocumentNotFound):
                documents.read(ref_a)
        with rls.context(rls.CLOSED), pytest.raises(documents.DocumentNotFound):
            documents.read(ref_b)

    def test_models_by_organization(self, org_b, isolated_storage):
        from api.services import documents
        from api.services.model_versions import ModelNotFound, ModelStore, model_key

        content = f"[TITLE]\n{BRAND} {uuid.uuid4()}\n[END]\n".encode()
        sha = hashlib.sha256(content).hexdigest()
        with rls.context(rls.for_organization(org_b.org, org_b.usuario)), SessionLocal() as s:
            version = ModelStore(s).promote(org_b.red, content, source="reemplazo")
            s.commit()
            assert version.object_key == model_key(sha, org_b.org) == f"org/{org_b.org}/modelos/{sha}.inp"
            assert ModelStore(s).read(sha) == content
        with rls.context(rls.for_organization(ORG_A)), SessionLocal() as s:
            store = ModelStore(s)
            with pytest.raises(ModelNotFound):
                store.active_version(org_b.red)
            assert store.version(version.id) is None
            with pytest.raises(documents.DocumentNotFound):
                store.read(sha)
            with pytest.raises(documents.DocumentNotFound):
                store.read(sha, organization_id=org_b.org)
            with pytest.raises(ModelNotFound):
                store.promote(org_b.red, content + b"; A", source="reemplazo")
        with SessionLocal() as s:
            # System mode (beat, init): without an organization, it finds it by the recorded key
            assert rls.current_organization() is None
            assert ModelStore(s).read(sha) == content
            assert (
                s.execute(text("SELECT count(*) FROM model_versions WHERE network_id = :r"), {"r": org_b.red}).scalar()
                == 1
            )
            s.execute(text("UPDATE networks SET model_version_id = NULL WHERE id = :r"), {"r": org_b.red})
            s.execute(text("DELETE FROM model_versions WHERE network_id = :r"), {"r": org_b.red})
            s.commit()

    def test_download_of_a_report_of_b(self, client, org_b):
        r = client.get(f"/api/v1/reports/download/{org_b.reporte}", headers=_h(org_b.token_a))
        assert r.status_code == 404 and BRAND not in r.text


# ─── Public verification ────────────────────────────────────────────────────


class TestPublicVerification:
    def test_verifying_without_session_only_shows_that_document(self, client, org_b):
        r = client.get(f"/api/v1/audits/verify/{org_b.huella_dictamen}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["is_valid"] is True and body["project"] == f"{BRAND} proyecto"
        # Nothing of the organization, the network or other documents
        text_value = r.text.lower()
        assert "organizacion" not in text_value and "zqxb red" not in text_value and "network_id" not in text_value
        assert "red_id" not in text_value

    def test_unknown_fingerprint(self, client, org_b):
        assert client.get(f"/api/v1/audits/verify/{'0' * 64}").status_code == 404


# ─── Retired aliases ────────────────────────────────────────────────────────


class TestOperatorScripts:
    """Backup and migrations run outside the API, with the context closed by default: they switch to system."""

    def test_manifest_with_the_context_closed_by_default(self, capsys):
        from scripts import backup

        rls.use_defaults(rls.CLOSED)
        try:
            assert backup.main(["manifiesto"]) == 0
            assert rls.current() is rls.SYSTEM
        finally:
            rls.use_defaults(rls.SYSTEM)
        manifest = json.loads(capsys.readouterr().out)
        assert manifest["alembic_version"] and manifest["conteos"]["networks"] >= 1

    def test_backup_compat_runs_on_the_host_without_the_api_package(self, tmp_path):
        """restore.sh runs it with python3 on the host, before touching anything: standard library only."""
        import subprocess
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        m = tmp_path / "manifiesto.json"
        m.write_text(json.dumps({"alembic_version": "0016_organizaciones_rls"}))
        r = subprocess.run(  # noqa: S603 - fixed interpreter and arguments of the test
            [sys.executable, "-I", str(root / "src/scripts/backup_compat.py"), str(m), str(root)],
            capture_output=True,
            text=True,
            env={"PATH": os.environ.get("PATH", "")},
            check=False,
        )
        assert r.returncode == 0, r.stderr
        assert r.stdout.splitlines() == ["", "alembic"]


class TestRetiredAliases:
    """ADR 0018: the ``municipio`` aliases of F13 were retired in E0i4."""

    def test_municipios_no_longer_exists(self, client, admin_token):
        assert client.get("/api/v1/networks/", headers=_h(admin_token)).status_code == 200
        assert client.get("/api/v1/municipios/", headers=_h(admin_token)).status_code == 404

    def test_the_old_parameter_does_not_choose_a_network(self, client, admin_token):
        r = client.get("/api/v1/overview/dashboard?municipio_id=1", headers=_h(admin_token))
        assert r.status_code == 422 and r.json()["errors"][0]["field"] == "network_id"


# ─── Migration of an F27b installation ──────────────────────────────────────


@pytest.fixture
def temporary_database():
    from tests.test_f09_alembic import temporary_database as factory

    gen = factory.__wrapped__()
    yield next(gen)
    with contextlib.suppress(StopIteration):
        next(gen)


F27B_DATA = """
INSERT INTO municipios (id, codigo, nombre, activo) VALUES (901, 'f13_a', 'Red F13', TRUE),
    (902, 'f13_b', 'red f13 ', TRUE);
INSERT INTO nodos (id, municipio_id, tipo) VALUES ('N1', 901, 'junction'), ('N1', 902, 'junction');
INSERT INTO usuarios (id, rol_id, username, email, hashed_password, activo)
    VALUES (9901, (SELECT id FROM roles WHERE nombre = 'admin'), 'f13_firmante', 'f13@prueba.invalid', 'x', TRUE);
INSERT INTO perfiles_profesionales (id, usuario_id, nombre_completo, profesion, matricula, matricula_expedida,
    consentimiento_en, finalidad_version) VALUES (9902, 9901, 'Firmante ficticio', 'Ingeniería civil',
    'PRUEBA-0001-FICT', '2020-01-01', NOW(), 'v1');
INSERT INTO reportes_generados (id, municipio_id, periodo_inicio, periodo_fin, ruta_archivo)
    VALUES (9301, 901, '2026-01-01', '2026-01-07', 'obj:reportes/f13.pdf');
INSERT INTO documentos_firmados (id, tipo, referencia_id, titulo, estado, huella_contenido, datos_render,
    pdf_base_ruta, pdf_base_sha256, firmante_id, perfil_id, firmante, declaracion, firma_tipo, huella_firma,
    pdf_firmado_ruta, pdf_firmado_sha256, firmado_en)
    VALUES (9401, 'reporte_regulatorio', 9301, 'Reporte F13', 'firmado', repeat('a', 64),
    '{"municipio_id": 901, "municipio": "Red F13"}', 'obj:reportes/f13.pdf', repeat('b', 64), 9901, 9902,
    '{"nombre": "Firmante ficticio", "profesion": "Ingeniería civil", "matricula": "PRUEBA-0001-FICT"}',
    'Declaro', 'electronica', repeat('c', 64), 'obj:documentos/f13_firmado.pdf', repeat('d', 64), NOW())
"""


class TestMigrationF27b:
    def test_install_with_data_moves_to_the_initial_organization(self, temporary_database, monkeypatch):
        from alembic import command
        from api.core.connection import build_engine
        from api.services import signature
        from scripts import migrations as mig

        url = temporary_database()
        command.upgrade(mig.configuration(url), "0014_gestion_usuarios")
        eng = build_engine(url)
        with eng.begin() as conn:
            for s in [x.strip() for x in F27B_DATA.split(";\n") if x.strip()]:
                conn.execute(text(s))
        with eng.connect() as conn:
            doc_before = dict(conn.execute(text("SELECT * FROM documentos_firmados WHERE id = 9401")).mappings().one())
            rep_before = conn.execute(text("SELECT id_visible, sha256_hash FROM reportes_generados")).one()

        monkeypatch.setenv("ORGANIZACION_INICIAL_NOMBRE", "Operador ficticio F13")
        command.upgrade(mig.configuration(url), "head")
        mig.prepare_rls(url)
        with eng.connect() as conn:
            doc = dict(conn.execute(text("SELECT * FROM signed_documents WHERE id = 9401")).mappings().one())
            assert doc.pop("organization_id") == 1
            assert doc == english_row(doc_before)  # SHA-256, hashes, paths and render data intact
            verified = signature.verify(conn, "c" * 64)
            assert verified and verified["is_valid"] is True
            assert (verified["pdf_sha256"], verified["content_hash"]) == ("d" * 64, "a" * 64)
            assert verified["signed_at"] == doc_before["firmado_en"].isoformat()
            assert (
                conn.execute(text("SELECT public_id AS id_visible, sha256 AS sha256_hash FROM generated_reports")).one()
                == rep_before
            )
            org = conn.execute(
                text("SELECT id, code AS codigo, name AS nombre, is_initial AS inicial FROM organizations")
            ).all()
            assert [tuple(o) for o in org] == [(1, "inicial", "Operador ficticio F13", True)]
            networks = conn.execute(
                text(
                    "SELECT id, code AS codigo, name AS nombre, organization_id AS organizacion_id FROM networks WHERE id > 900 ORDER BY id"
                )
            ).all()
            # Repeated names in the organization (ignoring case and spaces): the second one carries a suffix
            assert [tuple(r) for r in networks] == [(901, "f13_a", "Red F13", 1), (902, "f13_b", "red f13 (2)", 1)]
            assert conn.execute(text("SELECT count(*) FROM nodes WHERE network_id IN (901, 902)")).scalar() == 2
            assert (
                conn.execute(text("SELECT organization_id AS organizacion_id FROM users WHERE id = 9901")).scalar() == 1
            )
        # With organization 1 everything is seen; with another, nothing
        with eng.begin() as conn:
            conn.execute(text("SELECT set_config('role', 'aquality_rls', true), set_config('app.org_id', '1', true)"))
            assert conn.execute(text("SELECT count(*) FROM signed_documents")).scalar() == 1
            assert conn.execute(text("SELECT count(*) FROM nodes WHERE network_id > 900")).scalar() == 2
        with eng.begin() as conn:
            conn.execute(text("SELECT set_config('role', 'aquality_rls', true), set_config('app.org_id', '2', true)"))
            assert conn.execute(text("SELECT count(*) FROM signed_documents")).scalar() == 0
            assert conn.execute(text("SELECT count(*) FROM networks")).scalar() == 0
        # And the way back leaves the database as it was (renaming included)
        command.downgrade(mig.configuration(url), "0014_gestion_usuarios")
        with eng.connect() as conn:
            assert (
                dict(conn.execute(text("SELECT * FROM documentos_firmados WHERE id = 9401")).mappings().one())
                == doc_before
            )
            assert conn.execute(text("SELECT nombre FROM municipios WHERE id = 902")).scalar() == "red f13 "
        eng.dispose()


NAME_99 = "Red de demostración — Cereté (Córdoba) — sintética, construida con información pública (SSPD, DANE,"


class TestMigration0016LongNames:
    """D-M2-1 (F24c): the suffix " (n)" of the repeated name fits in ``redes.nombre`` (varchar(100))."""

    def test_two_networks_with_the_same_99_character_name(self, temporary_database):
        from alembic import command
        from api.core.connection import build_engine
        from scripts import migrations as mig

        assert len(NAME_99) == 99  # the exact case of the M2 check report
        url = temporary_database()
        command.upgrade(mig.configuration(url), "0015_renombre_red")
        eng = build_engine(url)
        with eng.begin() as conn:
            length = conn.execute(
                text(
                    "SELECT character_maximum_length FROM information_schema.columns "
                    "WHERE table_name = 'redes' AND column_name = 'nombre'"
                )
            ).scalar()
            assert length == 100
            for i, code in enumerate(["demo_9", "demo_10", "demo_11"]):
                conn.execute(
                    text("INSERT INTO redes (id, codigo, nombre, activo) VALUES (:i, :c, :n, TRUE)"),
                    {"i": 950 + i, "c": code, "n": NAME_99 if i < 2 else NAME_99.upper() + " "},
                )
        # Before F24c this failed with StringDataRightTruncation (99 + " (2)" = 103 > 100)
        command.upgrade(mig.configuration(url), "0016_organizaciones_rls")
        with eng.connect() as conn:
            names = [r[0] for r in conn.execute(text("SELECT nombre FROM redes WHERE id >= 950 ORDER BY id"))]
        assert names[0] == NAME_99  # the first one keeps its name
        assert names[1] == NAME_99[:96].rstrip() + " (2)"
        assert names[2] == NAME_99.upper()[:96].rstrip() + " (3)"
        assert all(len(n) <= 100 for n in names)
        assert len({n.strip().lower() for n in names}) == 3
        # The way back returns the full original names
        command.downgrade(mig.configuration(url), "0015_renombre_red")
        with eng.connect() as conn:
            original_items = [r[0] for r in conn.execute(text("SELECT nombre FROM redes WHERE id >= 950 ORDER BY id"))]
        assert original_items == [NAME_99, NAME_99, NAME_99.upper() + " "]
        eng.dispose()

    def test_short_names_stay_as_before_the_fix(self):
        """An installation that already went through 0016 does not change: the cut only acts if the suffix does not fit.

        Alembic does not run an applied revision again, and for short names the result of the fixed block is
        identical to the earlier one (``left(nombre, 190) || ' (n)'``), so the databases migrated before and after
        F24c have the same names.
        """
        from pathlib import Path

        source = Path("alembic/versions/0016_organizaciones_rls.py").read_text(encoding="utf-8")
        assert "character_maximum_length" in source
        assert "- length(sufijo)" in source
