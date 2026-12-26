"""
F2 — Access security.

- Cross-cutting test: every non-public route of app.routes answers 401 without a token and
  declares require_role; every role used in require_role exists in `roles`.
- Login attempt limit in Redis (per IP and per user): 10 failures → 429 with Retry-After.
- Sessions: 30-minute access tied to a session in Redis, rotating refresh, revocation on
  sign-out and on password change.
- SCADA WebSocket: session of the httpOnly cookie and allowed role.
- /auth/session (Caddy's forward_auth for /tiles) and Martin configuration.
- Access log.
"""

import re
from datetime import UTC
from pathlib import Path

import jwt
import pytest
import yaml
from fastapi.routing import APIRoute, APIWebSocketRoute
from sqlalchemy import text
from starlette.testclient import WebSocketDenialResponse

from api.core import sessions
from api.core.database import SessionLocal
from api.core.security import ALGORITHM, SECRET_KEY, USED_ROLES, create_access_token, hash_password
from tests.auth_util import tokens_for

ROOT = Path(__file__).resolve().parent.parent

# The only public routes (PLAN_MAESTRO §1.1)
PUBLIC_ROUTES = {
    ("GET", "/health"),
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/audits/verify/{fingerprint}"),
    # The address printed in the QR of the documents delivered before E0i4
    ("GET", "/api/v1/auditoria/verificar/{huella}"),
    # F12: visit plan through a read-only link. It requires a valid token in the body (without it, it answers 422/404)
    # and that token opens no other route: covered by test_visit_token_opens_no_other_route.
    ("POST", "/api/v1/visits/link"),
}
# They authenticate with the refresh cookie (the access may have expired), not with require_role. Without cookies they
# answer 401 like the rest.
REFRESH_ROUTES = {
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/logout"),
}


def _leaves(routes):
    """
    Effective routes of the app. Recent FastAPI groups each include_router in its own node
    (with `effective_candidates`); earlier versions flatten the routes in app.routes. Both forms
    are covered.
    """
    for r in routes:
        if hasattr(r, "effective_candidates"):
            yield from _leaves(r.effective_candidates())
        else:
            yield r


def _api_routes():
    from api.main import app

    for r in _leaves(app.routes):
        if isinstance(getattr(r, "original_route", r), APIRoute):
            for m in sorted(r.methods):
                yield m, r


def _ws_routes():
    from api.main import app

    routes = []
    for r in _leaves(app.routes):
        original = getattr(r, "original_route", r)
        if isinstance(original, APIWebSocketRoute):
            routes.append(original.path)
    return routes


def _concrete_path(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _uses_require_role(dependant) -> bool:
    if getattr(dependant.call, "roles_permitidos", None) is not None:
        return True
    return any(_uses_require_role(d) for d in dependant.dependencies)


def _roles_of(dependant) -> set:
    roles = set(getattr(dependant.call, "roles_permitidos", None) or [])
    for d in dependant.dependencies:
        roles |= _roles_of(d)
    return roles


def _create_user(username: str, password: str, role: str) -> int:
    with SessionLocal() as db:
        role_id = db.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": role}).scalar()
        uid = db.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:r, :u, :e, :n, :h, TRUE)
            ON CONFLICT (username) DO UPDATE
              SET hashed_password = EXCLUDED.hashed_password, role_id = EXCLUDED.role_id, is_active = TRUE
            RETURNING id
        """),
            {"r": role_id, "u": username, "e": f"{username}@test.local", "n": username, "h": hash_password(password)},
        ).scalar()
        db.commit()
    return uid


def _login(client, username, password):
    return client.post("/api/v1/auth/login", data={"username": username, "password": password})


# =============================================================================
# Test transversal
# =============================================================================


class TestCrossCutting:
    def test_non_public_routes_answer_401_without_token(self, client):
        unprotected = []
        reviewed = 0
        for method, path in _api_routes():
            if (method, path.path) in PUBLIC_ROUTES:
                continue
            client.cookies.clear()
            resp = client.request(method, _concrete_path(path.path))
            reviewed += 1
            if resp.status_code != 401:
                unprotected.append(f"{method} {path.path} → {resp.status_code}")
        assert reviewed > 50, "El recorrido no encontró las rutas de la app"
        assert not unprotected, "Rutas no públicas que no exigen sesión:\n" + "\n".join(unprotected)

    def test_non_public_routes_declare_require_role(self):
        assert len(list(_api_routes())) > 50, "El recorrido no encontró las rutas de la app"
        missing = [
            f"{m} {r.path}"
            for m, r in _api_routes()
            if (m, r.path) not in PUBLIC_ROUTES | REFRESH_ROUTES and not _uses_require_role(r.dependant)
        ]
        assert not missing, "Rutas sin require_role:\n" + "\n".join(missing)

    def test_require_role_roles_exist_in_the_roles_table(self, db):
        from api.main import app  # noqa: F401  (imports every router)

        existing_items = {r[0] for r in db.execute(text("SELECT name FROM roles"))}
        used_items = set(USED_ROLES)
        for _, r in _api_routes():
            used_items |= _roles_of(r.dependant)
        assert used_items, "No se registró ningún rol de require_role"
        unknown_items = used_items - existing_items
        assert not unknown_items, f"require_role usa roles que no existen en `roles`: {sorted(unknown_items)}"

    def test_public_visit_route_requires_a_current_token(self, client):
        """F12: the only new public route answers nothing useful without a valid token."""
        assert client.post("/api/v1/visits/link").status_code == 422
        r = client.post("/api/v1/visits/link", json={"token": "x" * 43})
        assert r.status_code == 404
        assert "venció o fue revocado" in r.json()["detail"]

    def test_visit_token_opens_no_other_route(self, client, db):
        """
        F12: the token of the read-only link of a visit plan, used as a Bearer or as an access
        cookie, gives access to no route of the app (all answer 401); only the public route returns
        its plan.
        """
        from api.services import visits as svc

        network_id = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
        node = db.execute(
            text("SELECT id FROM nodes WHERE network_id = :r AND type = 'junction' AND is_active ORDER BY id LIMIT 1"),
            {"r": network_id},
        ).scalar()
        from datetime import datetime

        plan = svc.create_plan(
            db,
            network_id=network_id,
            name="F2 token de visita",
            notes=None,
            visit_date=datetime.now(UTC),
            nodes=[node],
            limit=1,
            user_id=None,
        )
        token = svc.create_link(db, plan["id"], 1, None)["token"]
        db.commit()
        try:
            open_items = []
            reviewed = 0
            for method, path in _api_routes():
                if (method, path.path) in PUBLIC_ROUTES:
                    continue
                url = _concrete_path(path.path).replace("/planes/1", f"/planes/{plan['id']}")
                for attempt in ("bearer", "cookie"):
                    client.cookies.clear()
                    if attempt == "bearer":
                        resp = client.request(method, url, headers={"Authorization": f"Bearer {token}"})
                    else:
                        client.cookies.set("access_token", token)
                        resp = client.request(method, url)
                    reviewed += 1
                    if resp.status_code != 401:
                        open_items.append(f"{method} {path.path} ({attempt}) → {resp.status_code}")
            client.cookies.clear()
            assert reviewed > 100
            assert not open_items, "El token de visita abrió rutas:\n" + "\n".join(open_items)
            r = client.post("/api/v1/visits/link", json={"token": token})
            assert r.status_code == 200 and r.json()["name"] == "F2 token de visita"
        finally:
            db.execute(text("DELETE FROM visit_plans WHERE id = :p"), {"p": plan["id"]})
            db.commit()

    def test_websocket_scada_is_the_only_ws_route_and_is_protected(self, client):
        ws = _ws_routes()
        assert len(ws) == 1 and ws[0].endswith("/scada/control/ws/{network_id}"), ws
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect("/api/v1/scada/control/ws/1"):
                pass
        assert exc.value.status_code == 401

    def test_node_endpoints_removed(self, client, admin_token):
        h = {"Authorization": f"Bearer {admin_token}"}
        for path in ("/api/v1/networks/1/nodes", "/api/v1/networks/1/nodes/geojson", "/api/v1/networks/1/stats"):
            assert client.get(path, headers=h).status_code == 404, path
        assert not (ROOT / "src" / "api" / "routers" / "nodos.py").exists()


# =============================================================================
# Login attempt limit
# =============================================================================


class TestLoginLimit:
    USER = "f2_bloqueo"
    PASSWORD = "ClaveBloqueoF2!2026"

    def test_ten_failures_return_429_with_retry_after(self, client):
        _create_user(self.USER, self.PASSWORD, "ingeniero")
        try:
            for i in range(1, sessions.LOGIN_MAX_FAILURES):
                r = _login(client, self.USER, "incorrecta")
                assert r.status_code == 401, f"intento {i}: {r.status_code}"
            r = _login(client, self.USER, "incorrecta")
            assert r.status_code == 429
            retry = int(r.headers["Retry-After"])
            assert 0 < retry <= sessions.LOGIN_LOCKOUT_SECONDS
            assert "Demasiados intentos" in r.json()["detail"]
            # Locked even though the password is now right
            r = _login(client, self.USER, self.PASSWORD)
            assert r.status_code == 429
            assert "Retry-After" in r.headers
        finally:
            sessions.clear_user_failures(self.USER)

    def test_separate_redis_counters_by_ip_and_by_user(self):
        cli = sessions.redis_client()
        user = "f2_contador_usuario"
        ips = [f"203.0.113.{i}" for i in range(1, 12)]
        try:
            # A user attacked from different IPs: the user is locked
            for ip in ips[: sessions.LOGIN_MAX_FAILURES - 1]:
                assert sessions.record_login_failure(ip, user) == 0
            assert sessions.record_login_failure(ips[9], user) > 0
            assert sessions.login_lockout("198.51.100.1", user) > 0
            # ...but those IPs are not locked for other users
            assert sessions.login_lockout(ips[0], "otro_usuario") == 0
            # An IP that tries many users: the IP is locked
            ip = "198.51.100.77"
            for i in range(sessions.LOGIN_MAX_FAILURES):
                sessions.record_login_failure(ip, f"f2_u{i}")
            assert sessions.login_lockout(ip, "cualquiera") > 0
            assert sessions.login_lockout("198.51.100.78", "cualquiera") == 0
            # The keys live in Redis with an expiry (not in the memory of the process)
            assert 0 < cli.ttl(f"aq:login:fallos:ip:{ip}") <= sessions.LOGIN_LOCKOUT_SECONDS
        finally:
            for key in cli.scan_iter("aq:login:fallos:*"):
                cli.delete(key)

    def test_correct_login_clears_the_user_counter(self, client):
        _create_user(self.USER, self.PASSWORD, "ingeniero")
        for _ in range(3):
            assert _login(client, self.USER, "incorrecta").status_code == 401
        assert _login(client, self.USER, self.PASSWORD).status_code == 200
        assert sessions.redis_client().get(f"aq:login:fallos:usuario:{self.USER}") is None


# =============================================================================
# Sessions, refresh and revocation
# =============================================================================


class TestSessions:
    USER = "f2_sesion"
    PASSWORD = "ClaveSesionF2!2026"

    @pytest.fixture(autouse=True)
    def _user(self):
        self.uid = _create_user(self.USER, self.PASSWORD, "ingeniero")

    def test_access_lasts_30_min_and_carries_the_session(self, client):
        r = _login(client, self.USER, self.PASSWORD)
        assert r.status_code == 200
        assert r.json()["expires_in"] == 30 * 60
        p = jwt.decode(r.json()["access_token"], SECRET_KEY, algorithms=[ALGORITHM])
        assert p["typ"] == "access" and p["sid"]
        assert p["exp"] - p["iat"] == 30 * 60
        # httpOnly cookies: access at "/", refresh only at /api/v1/auth
        cookies = r.headers.get_list("set-cookie")
        access = next(c for c in cookies if c.startswith("access_token="))
        refresh = next(c for c in cookies if c.startswith("refresh_token="))
        assert "HttpOnly" in access and "Max-Age=1800" in access and "Path=/" in access
        assert "HttpOnly" in refresh and "Path=/api/v1/auth" in refresh

    def test_token_without_a_session_answers_401(self, client):
        tok = create_access_token({"sub": self.USER, "user_id": self.uid})
        r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 401

    def test_logout_revokes_the_token(self, client):
        tok = _login(client, self.USER, self.PASSWORD).json()["access_token"]
        client.cookies.clear()
        h = {"Authorization": f"Bearer {tok}"}
        assert client.get("/api/v1/auth/me", headers=h).status_code == 200
        assert client.post("/api/v1/auth/logout", headers=h).status_code == 204
        # The signature and the exp are still valid, but the session no longer exists
        assert client.get("/api/v1/auth/me", headers=h).status_code == 401
        assert client.get("/api/v1/network-elements/nodes", params={"network_id": 1}, headers=h).status_code == 401

    def test_logout_by_cookie_clears_cookies(self, client):
        assert _login(client, self.USER, self.PASSWORD).status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 200
        r = client.post("/api/v1/auth/logout")
        assert r.status_code == 204
        deleted = " ".join(r.headers.get_list("set-cookie"))
        assert 'access_token=""' in deleted and 'refresh_token=""' in deleted
        assert client.get("/api/v1/auth/me").status_code == 401

    def test_refresh_rotates_and_a_reused_refresh_revokes_the_session(self, client):
        assert _login(client, self.USER, self.PASSWORD).status_code == 200
        refresh_1 = client.cookies.get("refresh_token")
        r = client.post("/api/v1/auth/refresh")
        assert r.status_code == 200
        refresh_2 = client.cookies.get("refresh_token")
        assert refresh_2 and refresh_2 != refresh_1
        new_access = r.json()["access_token"]
        h = {"Authorization": f"Bearer {new_access}"}
        client.cookies.clear()
        assert client.get("/api/v1/auth/me", headers=h).status_code == 200

        # Someone reuses the old refresh: 401 and the whole session is revoked
        client.cookies.set("refresh_token", refresh_1, path="/api/v1/auth")
        assert client.post("/api/v1/auth/refresh").status_code == 401
        assert client.get("/api/v1/auth/me", headers=h).status_code == 401
        client.cookies.clear()
        client.cookies.set("refresh_token", refresh_2, path="/api/v1/auth")
        assert client.post("/api/v1/auth/refresh").status_code == 401

    def test_refresh_without_cookie_or_with_an_access_token_answers_401(self, client):
        assert client.post("/api/v1/auth/refresh").status_code == 401
        tok = tokens_for(self.USER)["access_token"]
        client.cookies.set("refresh_token", tok, path="/api/v1/auth")
        assert client.post("/api/v1/auth/refresh").status_code == 401

    def test_changing_password_revokes_the_other_sessions(self, client):
        other = tokens_for(self.USER)["access_token"]
        current = tokens_for(self.USER)["access_token"]
        r = client.post(
            "/api/v1/auth/change-password",
            json={"current_password": self.PASSWORD, "new_password": "OtraClaveF2!2026"},
            headers={"Authorization": f"Bearer {current}"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["revoked_sessions"] >= 1
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {other}"}).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {current}"}).status_code == 200

    def test_deactivated_user_loses_access(self, client):
        tok = tokens_for(self.USER)["access_token"]
        with SessionLocal() as db:
            db.execute(text("UPDATE users SET is_active = FALSE WHERE id = :u"), {"u": self.uid})
            db.commit()
        try:
            assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
        finally:
            with SessionLocal() as db:
                db.execute(text("UPDATE users SET is_active = TRUE WHERE id = :u"), {"u": self.uid})
                db.commit()


# =============================================================================
# SCADA WebSocket and session check for /tiles
# =============================================================================


class TestWebSocketAndTiles:
    def test_ws_without_cookie_answers_401(self, client):
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect("/api/v1/scada/control/ws/1"):
                pass
        assert exc.value.status_code == 401

    def test_ws_ignores_a_token_in_the_query_string(self, client, admin_token):
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect(f"/api/v1/scada/control/ws/1?token={admin_token}"):
                pass
        assert exc.value.status_code == 401

    def test_ws_ignores_the_authorization_header(self, client, admin_token):
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect(
                "/api/v1/scada/control/ws/1", headers={"Authorization": f"Bearer {admin_token}"}
            ):
                pass
        assert exc.value.status_code == 401

    def test_ws_forbidden_role_answers_403(self, client, operator_token):
        client.cookies.set("access_token", f"Bearer {operator_token}")
        with pytest.raises(WebSocketDenialResponse) as exc:
            with client.websocket_connect("/api/v1/scada/control/ws/1"):
                pass
        assert exc.value.status_code == 403

    def test_ws_with_session_cookie_and_allowed_role_receives_data(self, client, admin_token):
        client.cookies.set("access_token", f"Bearer {admin_token}")
        with client.websocket_connect("/api/v1/scada/control/ws/1") as ws:
            data = ws.receive_json()
        assert data["type"] == "scada_update"
        assert data["network_id"] == 1

    def test_session_for_tiles(self, client, admin_token):
        assert client.get("/api/v1/auth/session").status_code == 401
        client.cookies.set("access_token", f"Bearer {admin_token}")
        assert client.get("/api/v1/auth/session").status_code == 204

    def test_caddy_protects_tiles_with_forward_auth(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        block = caddy[caddy.index("handle_path /tiles/*") :]
        block = block[: block.index("\n\t}\n")]
        assert "forward_auth" in block
        # F13: the API also decides whether the requested network (or organization) belongs to the user
        assert "uri /api/v1/auth/tiles" in block
        assert block.index("forward_auth") < block.index("reverse_proxy {$MARTIN_UPSTREAM")

    def test_martin_only_publishes_the_tile_views(self):
        conf = yaml.safe_load((ROOT / "martin" / "config.yaml").read_text(encoding="utf-8"))
        pg = conf["postgres"]
        assert pg["auto_publish"] is False
        # F13: the views of every network are no longer published (there is no way to filter the organization); only
        # the functions per network or organization
        assert not pg.get("tables")
        # Step 0A of F27: only the two tile functions per network (same attributes as the views)
        assert set(pg.get("functions") or {}) == {"mvt_network_nodes", "mvt_network_pipes"}
        for compose in ("docker-compose.prod.yml", "docker-compose.yml"):
            martin = yaml.safe_load((ROOT / compose).read_text(encoding="utf-8"))["services"]["martin"]
            assert "--config" in martin["command"], compose
            assert any("martin/config.yaml" in v for v in martin["volumes"]), compose


# =============================================================================
# Access log
# =============================================================================


class TestAccessLog:
    USER = "f2_bitacora"
    PASSWORD = "ClaveBitacoraF2!2026"

    def test_login_and_failure_are_logged_with_ip(self, client, db):
        _create_user(self.USER, self.PASSWORD, "gerencia")
        mark = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM access_logs")).scalar()
        assert _login(client, self.USER, "incorrecta").status_code == 401
        assert _login(client, self.USER, self.PASSWORD).status_code == 200
        rows = db.execute(
            text("""
            SELECT action, succeeded, username, ip FROM access_logs
            WHERE id > :m AND username = :u ORDER BY id
        """),
            {"m": mark, "u": self.USER},
        ).fetchall()
        assert [(f.action, f.succeeded) for f in rows] == [("login_fallido", False), ("login", True)]
        assert all(f.ip for f in rows)

    def test_only_admin_queries_the_access_log(self, client, admin_token, operator_token):
        r = client.get("/api/v1/auth/access-logs", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 200
        assert r.json()["total"] >= 1
        r = client.get("/api/v1/auth/access-logs", headers={"Authorization": f"Bearer {operator_token}"})
        assert r.status_code == 403

    def test_rule_edit_is_logged(self, client, admin_token, db):
        h = {"Authorization": f"Bearer {admin_token}"}
        current = client.get("/api/v1/audits/rules", headers=h).json()["rules"][0]
        code = current["code"]
        mark = db.execute(text("SELECT COALESCE(MAX(id), 0) FROM access_logs")).scalar()
        body = {k: current.get(k) for k in ("min_value", "max_value", "confirmation_status", "article", "note")}
        body["is_active"] = current.get("is_active", True)
        r = client.put(f"/api/v1/audits/rules/{code}", json=body, headers=h)
        assert r.status_code == 200, r.text
        row = db.execute(
            text("""
            SELECT action, detail FROM access_logs WHERE id > :m AND action = 'regla_editada'
        """),
            {"m": mark},
        ).fetchone()
        assert row is not None and row.detail["codigo"] == code
