"""
S0 — Cleanup before the master plan.

One test (or more) per finding of `docs/auditorias/2026-12-14-auditoria-pre-plan-maestro.md`: the id of the
finding is in the name of the class or in the description. The data are fictitious.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from api.core import rls, sessions
from api.core.database import SessionLocal
from api.core.errors import DomainError
from api.core.rate_limit import RateLimiter
from api.core.security import hash_password
from api.routers import scada_control
from api.services import overview, remote_control, simulations
from core import tracked_task
from core.celery_app import celery_app
from tests.auth_util import token_for, tokens_for
from tests.owner_db import owner_session, owner_sql
from tests.test_f13_organizations import org_b  # noqa: F401 (fixture)

ROOT = Path(__file__).resolve().parent.parent
WS = "/api/v1/scada/control/ws"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def create_user():
    """Creates fictitious users of the initial organization and deletes them at the end."""
    ids = []

    def _create(role: str = "admin") -> SimpleNamespace:
        name, password = f"s0_{uuid.uuid4().hex[:8]}", uuid.uuid4().hex
        with SessionLocal() as s:
            uid = s.execute(
                text("""
                INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active, organization_id)
                SELECT :u, :e, :h, 'Persona Ficticia S0', r.id, TRUE, 1 FROM roles r WHERE r.name = :role
                RETURNING id
            """),
                {"u": name, "e": f"{name}@prueba.invalid", "h": hash_password(password), "role": role},
            ).scalar_one()
            s.commit()
        ids.append(uid)
        return SimpleNamespace(id=uid, username=name, email=f"{name}@prueba.invalid", password=password)

    yield _create
    with SessionLocal() as s:
        for sql in (
            "DELETE FROM scada_commands WHERE user_id = ANY(:i)",
            "DELETE FROM users WHERE id = ANY(:i)",  # access_logs keeps its rows, with user_id in NULL (E0a)
        ):
            s.execute(text(sql), {"i": ids})
        s.commit()


@pytest.fixture
def empty_network():
    """Fictitious network without balance, simulation or alerts."""
    with SessionLocal() as s:
        network = s.execute(
            text("INSERT INTO networks (code, name, is_active, organization_id) VALUES (:c, :c, TRUE, 1) RETURNING id"),
            {"c": f"s0_{uuid.uuid4().hex[:8]}"},
        ).scalar_one()
        s.commit()
    yield network
    with SessionLocal() as s:
        for table in ("alerts", "water_balance", "scada_commands", "async_tasks"):
            s.execute(text(f"DELETE FROM {table} WHERE network_id = :r"), {"r": network})  # noqa: S608
        s.execute(text("DELETE FROM networks WHERE id = :r"), {"r": network})
        s.commit()


def _execute(sql: str, **params) -> None:
    with SessionLocal() as s:
        s.execute(text(sql), params)
        s.commit()


def _delete_task(task_id: str) -> None:
    _execute("DELETE FROM async_tasks WHERE id = :t", t=task_id)


# ─── P0-02: login lockouts per organization ──────────────────────────────────


class TestP002LockoutsByOrganization:
    IP = "198.51.100.77"

    @pytest.fixture
    def scenario(self, client, org_b, create_user):  # noqa: F811
        """An account of A and one of B with failed attempts from the same IP."""
        admin_a, victim_a = create_user(), create_user("operador")
        s = SimpleNamespace(
            a=_auth(token_for(admin_a.username)),
            b=_auth(token_for("f13_admin_b")),
            victim_a=victim_a,
        )
        texts = [
            victim_a.username,
            victim_a.email,
            "f13_limitado_b",
            "f13_limitado_b@prueba.invalid",
            "s0_no_existe",
        ]
        for t in texts:
            sessions.record_login_failure(self.IP, t)
        yield s
        sessions.unlock_login("ip", self.IP)
        for t in texts:
            sessions.unlock_login("usuario", t)

    def _items(self, client, h) -> dict:
        r = client.get("/api/v1/auth/lockouts", headers=h)
        assert r.status_code == 200
        return r.json()

    def test_each_admin_sees_only_the_accounts_of_its_organization(self, client, scenario):
        a, b = self._items(client, scenario.a), self._items(client, scenario.b)
        from_a = {c["value"] for c in a["counters"]}
        from_b = {c["value"] for c in b["counters"]}
        # By username and by email: the counter stores what was typed
        assert {scenario.victim_a.username, scenario.victim_a.email} <= from_a
        assert from_b == {"f13_limitado_b", "f13_limitado_b@prueba.invalid"}
        assert not from_a & from_b
        for r in (a, b):
            assert r["visible_ips"] is False
            assert all(c["type"] == "usuario" for c in r["counters"]), "una IP no es de ninguna organización"
            assert "s0_no_existe" not in {c["value"] for c in r["counters"]}

    def test_the_lockout_of_another_organization_is_not_lifted(self, client, scenario):
        def ask(h, kind, value):
            return client.post("/api/v1/auth/lockouts/unlock", headers=h, json={"type": kind, "value": value})

        foreign_row = ask(scenario.a, "usuario", "F13_limitado_B")
        unknown = ask(scenario.a, "usuario", "s0_jamas_visto")
        assert foreign_row.status_code == unknown.status_code == 404
        # The response does not tell a foreign account from one that does not exist
        assert foreign_row.json()["detail"].replace("f13_limitado_b", "X") == unknown.json()["detail"].replace(
            "s0_jamas_visto", "X"
        )
        assert ask(scenario.a, "ip", self.IP).status_code == 403
        assert "f13_limitado_b" in {c["value"] for c in sessions.login_counters()}
        assert self.IP in {c["value"] for c in sessions.login_counters()}
        # Their own one is, and regardless of case
        assert ask(scenario.a, "usuario", scenario.victim_a.username.upper()).status_code == 200


# ─── P2-02: deactivated organization ─────────────────────────────────────────


def test_p202_inactive_organization_does_not_renew_the_session(client, org_b):  # noqa: F811
    def renew(tokens):
        client.cookies.clear()
        client.cookies.set("refresh_token", tokens["refresh_token"], path="/api/v1/auth")
        return client.post("/api/v1/auth/refresh")

    r = renew(tokens_for("f13_admin_b"))
    assert r.status_code == 200, r.text
    tokens = tokens_for("f13_admin_b")
    owner_sql("UPDATE organizations SET is_active = FALSE WHERE id = :o", o=org_b.org)
    try:
        assert renew(tokens).status_code == 401
    finally:
        owner_sql("UPDATE organizations SET is_active = TRUE WHERE id = :o", o=org_b.org)
        client.cookies.clear()
    # The session was revoked: reactivating the organization does not revive it
    assert client.get("/api/v1/auth/me", headers=_auth(tokens["access_token"])).status_code == 401


# ─── P1-03: remote control WebSocket ─────────────────────────────────────────


class TestP103WebSocket:
    @pytest.fixture(autouse=True)
    def fast(self, monkeypatch, client):
        monkeypatch.setattr(scada_control, "WS_INTERVAL_S", 0.05)
        client.cookies.clear()
        yield
        client.cookies.clear()

    def _rejection(self, client, network) -> int:
        with pytest.raises(WebSocketDenialResponse) as exc, client.websocket_connect(f"{WS}/{network}"):
            pass
        return exc.value.status_code

    def test_unchanged_initial_password_answers_403(self, client, create_user):
        u = create_user()
        client.cookies.set("access_token", f"Bearer {token_for(u.username)}")
        _execute("UPDATE users SET must_change_password = TRUE WHERE id = :i", i=u.id)
        assert self._rejection(client, 1) == 403

    def test_foreign_or_unknown_network_answers_404(self, client, create_user, org_b):  # noqa: F811
        client.cookies.set("access_token", f"Bearer {token_for(create_user().username)}")
        assert self._rejection(client, org_b.red) == 404
        assert self._rejection(client, 2147483000) == 404

    @pytest.mark.parametrize("reason", ["sesion", "cuenta", "rol", "clave"])
    def test_losing_access_closes_the_connection(self, client, create_user, reason):
        u = create_user()
        tokens = tokens_for(u.username)
        client.cookies.set("access_token", f"Bearer {tokens['access_token']}")
        with client.websocket_connect(f"{WS}/1") as ws:
            assert ws.receive_json()["type"] == "scada_update"
            if reason == "sesion":
                assert client.post("/api/v1/auth/logout").status_code in (200, 204)
            else:
                _execute(
                    {
                        "cuenta": "UPDATE users SET is_active = FALSE WHERE id = :i",
                        "rol": """UPDATE users SET role_id = (SELECT id FROM roles WHERE name = 'operador')
                                   WHERE id = :i""",
                        "clave": "UPDATE users SET must_change_password = TRUE WHERE id = :i",
                    }[reason],
                    i=u.id,
                )
            with pytest.raises(WebSocketDisconnect) as exc:
                for _ in range(200):
                    ws.receive_json()
        assert exc.value.code == 1008

    def test_does_not_hold_database_connections_or_records(self, client, create_user):
        """Between sends no pool connection stays taken; on closing, the network leaves the registry (P3-03)."""
        from api.core.database import engine

        client.cookies.set("access_token", f"Bearer {token_for(create_user().username)}")
        scada_control.WS_INTERVAL_S = 30  # fast (monkeypatch) restores it
        before = engine.pool.checkedout()
        with client.websocket_connect(f"{WS}/1") as ws:
            ws.receive_json()
            assert engine.pool.checkedout() <= before
            assert 1 in scada_control._ws_connections
        assert 1 not in scada_control._ws_connections


# ─── P1-01, P2-01 and P3-02: remote control ──────────────────────────────────


def _order(network: int, user_id: int, status: str = "simulacion_exitosa") -> int:
    with SessionLocal() as s:
        cid = s.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id)
            VALUES ('S0-V1', 'closed', :e, :u, :r) RETURNING id
        """),
            {"e": status, "u": user_id, "r": network},
        ).scalar_one()
        s.commit()
    return cid


def _order_status(cid: int) -> str:
    with SessionLocal() as s:
        return s.execute(text("SELECT status FROM scada_commands WHERE id = :i"), {"i": cid}).scalar_one()


class TestRemoteControl:
    def test_p101_counts_the_active_unacknowledged_alerts(self, db, empty_network):
        assert remote_control.real_time_data(db, empty_network)["active_alerts"] == 0
        for active, acknowledged in ((True, "NULL"), (True, "NOW()"), (False, "NULL")):
            _execute(
                f"""INSERT INTO alerts (network_id, type, severity, description, is_active, acknowledged_at, organization_id)
                    VALUES (:r, 'presion_baja', 'alta', 'Alerta ficticia S0', :a, {acknowledged}, 1)""",  # noqa: S608
                r=empty_network,
                a=active,
            )
        db.rollback()
        data = remote_control.real_time_data(db, empty_network)
        assert data["type"] == "scada_update" and data["active_alerts"] == 1

    def test_p105_the_error_does_not_expose_internal_details(self):
        class Broken:
            def execute(self, *_a, **_k):
                raise RuntimeError("psycopg: host=interno password=x")

            def rollback(self):
                pass

        data = remote_control.real_time_data(Broken(), 1)
        assert data["type"] == "scada_error" and "interno" not in json.dumps(data)

    def test_p201_two_decisions_at_once_only_one_counts(self, empty_network, create_user):
        """The first approval has not committed yet; the simultaneous rejection waits and finds 'orden_registrada'."""
        requests_order, decide = create_user(), create_user()
        cid = _order(empty_network, requests_order.id)
        user = {"id": decide.id, "username": decide.username}
        result: list[object] = []

        def reject():
            with rls.context(rls.SYSTEM), SessionLocal() as s:
                try:
                    result.append(remote_control.reject(s, cid, "motivo ficticio", user))
                except DomainError as exc:
                    result.append(exc)

        with SessionLocal() as s:
            confirm, s.commit = s.commit, lambda: None
            remote_control.approve(s, cid, user, decide.password)
            thread = threading.Thread(target=reject)
            thread.start()
            thread.join(0.7)
            assert thread.is_alive(), "el segundo debe esperar el bloqueo de la fila"
            confirm()
        thread.join(10)
        assert isinstance(result[0], DomainError) and result[0].status in (400, 409)
        assert _order_status(cid) == "orden_registrada"

    def test_p201_the_simulation_does_not_revive_a_decided_order(self, empty_network, create_user):
        from api.tasks.scada_tasks import simulate_before_operating

        u = create_user()
        cid = _order(empty_network, u.id, "rechazado")
        with SessionLocal() as s:
            code = s.execute(text("SELECT code FROM networks WHERE id = 1")).scalar_one()
        simulate_before_operating(cid, "S0-V1", "closed", 1, code, u.id)
        assert _order_status(cid) == "rechazado"

    def test_p302_approving_does_not_say_it_executed(self, client, empty_network, create_user):
        requests_order, decide = create_user(), create_user()
        cid = _order(empty_network, requests_order.id)
        r = client.post(
            f"/api/v1/scada/control/commands/{cid}/approve",
            headers=_auth(token_for(decide.username)),
            json={"password": decide.password},
        )
        assert r.status_code == 200, r.text
        assert r.json()["message"] == "Orden registrada" and r.json()["status"] == "orden_registrada"


# ─── P1-02, P2-03 and P2-07: Celery tasks ────────────────────────────────────


class TestTasks:
    @pytest.mark.parametrize(
        ("path", "field", "name"),
        [
            ("/api/v1/networks/1/simulate", "task_id", "tasks.simulation_tasks.simulate_network_interactive"),
            (
                "/api/v1/network-elements/confidence/recompute?network_id=1",
                "band_task_id",
                "api.tasks.confidence_tasks.recompute_confidence_task",
            ),
        ],
    )
    def test_p102_the_task_is_recorded_and_can_be_queried(self, client, admin_token, monkeypatch, path, field, name):
        sent_items = []
        monkeypatch.setattr(celery_app, "send_task", lambda n, **k: sent_items.append((n, k)))
        r = client.post(path, headers=_auth(admin_token))
        assert r.status_code in (200, 202), r.text
        tid = r.json()[field]
        try:
            assert sent_items[0][0] == name and sent_items[0][1]["task_id"] == tid
            assert "queue" not in sent_items[0][1], "la cola la decide task_routes"
            with SessionLocal() as s:
                row = s.execute(
                    text("SELECT network_id, task_name FROM async_tasks WHERE id = :t"),
                    {"t": tid},
                ).one()
            assert tuple(row) == (1, name)
            tracked_task.mark_completed(tid, {"ok": True})
            advance = client.get(f"/api/v1/tasks/{tid}", headers=_auth(admin_token)).json()
            assert advance["state"] == "SUCCESS" and advance["result"] == {"ok": True}, advance
        finally:
            _delete_task(tid)

    def test_p102_no_route_enqueues_without_recording(self):
        """Outside `core.tracked_task.enqueue`, the API and its services do not send tasks directly."""
        pattern = re.compile(r"\.(send_task|apply_async|delay)\(")
        findings = [
            f"{f.relative_to(ROOT)}:{n}"
            for folder in ("routers", "services")
            for f in (ROOT / "src/api" / folder).rglob("*.py")
            for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
            if pattern.search(line)
        ]
        assert not findings, findings

    def test_p203_a_single_redis_client_per_process(self):
        assert tracked_task._redis() is tracked_task._redis()

    def test_p207_the_error_is_saved_once_and_before_exiting(self, monkeypatch):
        errors = []
        monkeypatch.setattr(tracked_task, "mark_error", lambda tid, m: errors.append((tid, m)))
        monkeypatch.setattr(tracked_task, "_count_execution", lambda *_a: 2 + tracked_task.max_redeliveries())

        @celery_app.task(bind=True, name="tests.s0.abandonada", base=tracked_task.TrackedTask)
        def _abandoned(self):
            raise AssertionError("no debe correr")

        # Without Celery's tracer (there is no on_failure): it is already recorded
        _abandoned.push_request(id="s0-directa", retries=0)
        try:
            with pytest.raises(tracked_task.AbandonedTask):
                _abandoned()
        finally:
            _abandoned.pop_request()
        assert [t for t, _ in errors] == ["s0-directa"]
        # With the tracer, on_failure does not repeat it
        errors.clear()
        assert _abandoned.apply(task_id="s0-tracer").failed()
        assert [t for t, _ in errors] == ["s0-tracer"]

    def test_failed_remote_control_simulation_does_not_show_as_completed(self):
        assert tracked_task._failed_result({"estado": "simulacion_fallida", "error": "sin modelo"}) == "sin modelo"
        assert tracked_task._failed_result({"estado": "rechazado"}) is None


# ─── P1-04: no invented zeros ────────────────────────────────────────────────


class TestP104NoData:
    def test_network_without_balance_or_simulation_returns_nulls(self, db, empty_network):
        t = overview.dashboard(db, empty_network)
        assert t["no_data"] is True
        for field in ("nrw_pct", "nrw_delta", "current_demand_lps", "demand_trend"):
            assert t[field] is None, field
        assert t["epanet_model"]["mean_pressure_mwc"] is None
        assert t["epanet_model"]["pressure_range"] == {"min": None, "max": None}
        numbers = {k: v for k, v in t["balance"].items() if k not in ("history_7d", "recommendations")}
        assert set(numbers.values()) == {None}
        assert t["balance"]["recommendations"][0].startswith("Sin datos de pérdidas")

    def test_a_measured_zero_is_still_zero_and_the_empty_is_null(self, db, empty_network):
        _execute(
            """INSERT INTO water_balance (network_id, timestamp, nrw_pct, real_losses_pct, nrw_source) VALUES
               (:r, NOW() - INTERVAL '1 day', 12.5, NULL, 'macromedicion'), (:r, NOW(), 0, NULL, 'macromedicion')""",
            r=empty_network,
        )
        t = overview.dashboard(db, empty_network)
        assert t["nrw_pct"] == 0.0 and t["nrw_delta"] == -12.5
        assert t["balance"]["real_losses_pct"] is None

    def test_balance_without_nrw_does_not_say_all_is_well(self, db, empty_network):
        _execute("INSERT INTO water_balance (network_id, timestamp, nrw_pct) VALUES (:r, NOW(), NULL)", r=empty_network)
        t = overview.dashboard(db, empty_network)
        assert t["nrw_pct"] is None and "estándares" not in " ".join(t["balance"]["recommendations"])
        line = overview.timeline(db, empty_network, 5)
        assert line["events"][0]["metadata"] == "IANC: Sin datos"

    def test_importer_keeps_the_quality_from_the_file(self):
        import wntr

        from epanet import importer

        wn = wntr.network.WaterNetworkModel()
        wn.add_junction("SIN", coordinates=(0, 0))
        wn.add_junction("CON", coordinates=(0, 0))
        wn.get_node("CON").initial_quality = 0.8
        read = {n: importer._node(wn, n, None, False) for n in ("SIN", "CON")}
        assert read["SIN"].initial_quality == 0.0 and read["CON"].initial_quality == 0.8


# ─── P1-05: errores internos ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("function", "path"),
    [("list_latest", "/api/v1/networks/1/simulations"), ("get_results", "/api/v1/simulations/1/results")],
)
def test_p105_an_unexpected_failure_does_not_expose_the_exception(admin_token, monkeypatch, function, path):
    from fastapi.testclient import TestClient

    from api.main import app

    def fails(*_a, **_k):
        raise RuntimeError("relation secreta_interna does not exist")

    monkeypatch.setattr(simulations, function, fails)
    r = TestClient(app, raise_server_exceptions=False).get(path, headers=_auth(admin_token))
    assert r.status_code == 500 and r.headers["content-type"].startswith("application/problem+json")
    assert "secreta_interna" not in r.text


# ─── P1-06, P2-04 and P3-01: observability and deployment ────────────────────


def test_p106_the_grafana_queries_are_valid_sql():
    """
    Each query of the dashboards is analysed against the real schema (EXPLAIN), with the permissions Grafana has.

    Since E0c, also those of `bi/`: revision 0025 creates the materialized views they read.
    """
    reviewed = 0
    with owner_session() as db:  # the role of Grafana; the application cannot switch to it (E0c2)
        db.execute(text("SET LOCAL ROLE grafana_bi"))
        for file in sorted((ROOT / "grafana/provisioning/dashboards").glob("*/*.json")):
            for sql in _sqls(json.loads(file.read_text(encoding="utf-8"))):
                query = _without_macros(sql)
                try:
                    with db.begin_nested():
                        db.execute(text("EXPLAIN " + query.replace(":", "\\:")))
                except DBAPIError as exc:
                    pytest.fail(f"{file.name}: {query}\n{exc}")
                reviewed += 1
    assert reviewed >= 20


def _sqls(node):
    if isinstance(node, dict):
        if isinstance(node.get("rawSql"), str) and node["rawSql"].strip():
            yield node["rawSql"]
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            yield from _sqls(child)


def _without_macros(sql: str) -> str:
    sql = re.sub(r"\$__timeFilter\(([^)]*)\)", r"\1 > NOW() - INTERVAL '1 day'", sql)
    sql = re.sub(r"\$__timeGroup(?:Alias)?\(([^,]*),[^)]*\)", r"date_trunc('hour', \1)", sql)
    sql = re.sub(r"\$__time(?:From|To)\(\)", "NOW()", sql)
    sql = re.sub(r"\$__time\(([^)]*)\)", r'\1 AS "time"', sql)
    return re.sub(r"'?\$\{?\w+(?::\w+)?\}?'?", "1", sql).rstrip().rstrip(";")


def test_p204_only_the_simulating_workers_warm_up_wntr():
    services = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
    for name in ("worker-general", "worker-ml"):
        assert services[name]["environment"].get("CELERY_PRECALENTAR") == "0", name


def test_p301_the_limiter_forgets_inactive_ips(monkeypatch):
    from api.core import rate_limit

    now = [1000.0]
    monkeypatch.setattr(rate_limit.time, "time", lambda: now[0])
    limiter = RateLimiter()
    for i in range(500):
        limiter.requests[f"10.0.{i // 250}.{i % 250}"].append(now[0])
    now[0] += limiter.window + 1
    limiter._purge(now[0])
    assert not limiter.requests
