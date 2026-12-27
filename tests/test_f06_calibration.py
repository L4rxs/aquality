"""
F6: calibration screen and pending items the plan assigned to it.

- Full flow through the API used by /calibrations, on an isolated COPY of the model (fixture
  `isolated_calibration`): upload the CSV per network, history, detail with the comparison
  candidate/active (MAE, applied and limited factors, nodes with location), mandatory phrase to
  approve without field validation, atomic approval and model versions.
- /docs, /redoc and /openapi.json only for `admin` (and in the walk of the cross-cutting F2
  test).
- Login lockouts: a successful login takes one failure off its IP; an admin sees and lifts
  lockouts from the interface, recorded in access_logs.
- Field validation thresholds (2 and 5 mwc of the frontend) in audit_rules.

The real `red_activa.inp` files are not written: the session fixture of conftest checks their
hash.
"""

from pathlib import Path

import pytest
from sqlalchemy import text

import api.tasks.calibration as cal
from api.core import sessions
from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import ADMIN_PASSWORD, token_for

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "frontend" / "aquality-web" / "src"

# The same test CSV of Week 2 (connections near nodes of Cereté).
CSV = (
    "conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud\n"
    "F6-001,3,2026,120.0,8.886,-75.813\n"
    "F6-002,3,2026,95.5,8.889,-75.806\n"
    "F6-003,3,2026,80.2,8.887,-75.803\n"
)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _user(username, role, key="ClaveF6Pruebas!2026"):
    with SessionLocal() as s:
        role_id = s.execute(text("SELECT id FROM roles WHERE name = :r"), {"r": role}).scalar()
        s.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:r, :u, :u || '@test.local', :u, :h, TRUE)
            ON CONFLICT (username) DO UPDATE
              SET hashed_password = EXCLUDED.hashed_password, role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"r": role_id, "u": username, "h": hash_password(key)},
        )
        s.commit()
    return token_for(username)


@pytest.fixture
def cerete_network(db):
    rid = db.execute(text("SELECT id FROM networks WHERE code = 'cerete'")).scalar()
    if rid is None:
        pytest.skip("la base de pruebas no tiene la red cerete")
    return rid


@pytest.fixture
def upload(client, admin_token, isolated_calibration, db, monkeypatch, cerete_network):
    """Uploads the CSV by network_id (like the screen); the pipeline runs here, on the copy."""
    monkeypatch.setattr(cal, "_get_pressure_measurements", lambda db, network_id, day_count=30: {})
    created = []

    def _upload_file():
        res = client.post(
            f"/api/v1/calibrations/upload?network_id={cerete_network}",
            files={"file": ("f6.csv", CSV.encode(), "text/csv")},
            headers=_auth(admin_token),
        )
        assert res.status_code == 202, res.text
        assert res.json()["network"] == "cerete" and res.json()["task_id"]
        r = isolated_calibration.runs[-1]
        created.append(r["calibracion_id"])
        return r

    yield _upload_file
    for cid in created:
        db.execute(text("DELETE FROM calibrations WHERE id = :i"), {"i": cid})
    db.commit()


def _bytes(p):
    with open(p, "rb") as f:
        return f.read()


class TestScreenFlow:
    def test_history_and_detail_compare_candidate_and_active(self, client, admin_token, upload, cerete_network):
        r = upload()
        assert r["estado"] == "calibrado_solo_facturacion"

        h = client.get(f"/api/v1/calibrations/history?network_id={cerete_network}", headers=_auth(admin_token)).json()
        assert h["network_id"] == cerete_network and h["total"] >= 1
        row = next(c for c in h["calibrations"] if c["id"] == r["calibracion_id"])
        assert row["status"] == "calibrado_solo_facturacion"
        assert row["executed_by_user"] == "test_admin_75"
        assert "SIN validación" in row["message"] and row["warning"]

        d = client.get(f"/api/v1/calibrations/history/{r['calibracion_id']}", headers=_auth(admin_token)).json()
        assert d["network"]["code"] == "cerete"
        assert d["can_approve"] is True and d["requires_phrase"] is True
        assert d["confirmation_phrase"] == cal.NO_VALIDATION_PHRASE
        # Without measurements: MAE "Sin datos" (None), never 0
        assert d["metrics"]["mae_before_mwc"] is None and d["metrics"]["mae_after_mwc"] is None
        assert d["metrics"]["mae_criterion_mwc"] == cal.MAE_THRESHOLD_MWC
        # Applied and limited factors (new columns of 026)
        assert d["factors"]["range"] == [cal.FACTOR_MIN, cal.FACTOR_MAX]
        assert d["factors"]["applied"] == len(d["nodes"]) > 0
        assert d["factors"]["clamped"] == sum(1 for n in d["nodes"] if n["was_clamped"])
        assert d["factors"]["without_clamp_data"] == 0
        for n in d["nodes"]:
            assert cal.FACTOR_MIN <= n["applied_factor"] <= cal.FACTOR_MAX
            assert n["computed_factor"] is not None
            assert n["was_clamped"] == (abs(n["computed_factor"] - n["applied_factor"]) > 1e-3)
            # Location for the map, of the right network (the ids are repeated between networks)
            assert n["lon"] is not None and n["lat"] is not None
        assert d["nodes_without_location"] == 0
        assert d["model"]["candidate_exists"] and d["model"]["is_obsolete"] is False
        assert d["model"]["base_sha256"] == d["model"]["active_sha256"]
        assert d["model"]["candidate_sha256"] == cal.file_sha256(r["archivo_candidato"])

    def test_mandatory_phrase_and_recorded_approval(
        self, client, admin_token, upload, isolated_calibration, cerete_network, db
    ):
        r = upload()
        cid = r["calibracion_id"]
        is_active = isolated_calibration.active_model
        original = _bytes(is_active)

        wrong = client.post(
            f"/api/v1/calibrations/{cid}/approve",
            headers=_auth(admin_token),
            json={"password": ADMIN_PASSWORD, "confirm_without_validation": True, "confirmation_text": "si"},
        )
        assert wrong.status_code == 422 and cal.NO_VALIDATION_PHRASE in wrong.json()["detail"]
        # E0a: the right phrase without the right password does not replace the model either
        denied = client.post(
            f"/api/v1/calibrations/{cid}/approve",
            headers=_auth(admin_token),
            json={
                "password": "errada",
                "confirm_without_validation": True,
                "confirmation_text": cal.NO_VALIDATION_PHRASE,
            },
        )
        assert denied.status_code == 403
        assert _bytes(is_active) == original

        ok = client.post(
            f"/api/v1/calibrations/{cid}/approve",
            headers=_auth(admin_token),
            json={
                "password": ADMIN_PASSWORD,
                "confirm_without_validation": True,
                "confirmation_text": cal.NO_VALIDATION_PHRASE,
            },
        )
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert _bytes(is_active) == _bytes(r["archivo_candidato"])
        assert body["model_sha256"] == cal.file_sha256(str(is_active))
        # F11: the promotion is a pointer change in the database; there are no temporary files

        row = db.execute(
            text("""SELECT status, approved_model_sha256, confirmation_text
                                  FROM calibrations WHERE id = :i"""),
            {"i": cid},
        ).fetchone()
        assert row == ("aprobado", body["model_sha256"], cal.NO_VALIDATION_PHRASE)
        b = db.execute(
            text("""SELECT detail FROM access_logs WHERE action = 'calibracion_aprobada'
                               ORDER BY id DESC LIMIT 1""")
        ).scalar()
        assert b["calibracion_id"] == cid and b["confirmacion_texto"] == cal.NO_VALIDATION_PHRASE

        v = client.get(f"/api/v1/calibrations/versions?network_id={cerete_network}", headers=_auth(admin_token)).json()
        assert v["active_model"]["sha256"] == body["model_sha256"]
        assert v["active_since_calibration"] == cid
        first = v["versions"][0]
        assert first["calibration_id"] == cid and first["is_active"] is True
        assert first["previous_sha256"] == cal.file_sha256(body["backup"])
        assert first["field_validated"] is False
        assert first["confirmed_without_validation"] == cal.NO_VALIDATION_PHRASE

        d = client.get(f"/api/v1/calibrations/history/{cid}", headers=_auth(admin_token)).json()
        assert d["can_approve"] is False and d["approved_by_user"] == "test_admin_75"

    def test_stale_candidate_is_flagged_in_the_detail(self, client, admin_token, upload):
        r1 = upload()
        r2 = upload()
        ok = client.post(
            f"/api/v1/calibrations/{r1['calibracion_id']}/approve",
            headers=_auth(admin_token),
            json={
                "password": ADMIN_PASSWORD,
                "confirm_without_validation": True,
                "confirmation_text": cal.NO_VALIDATION_PHRASE,
            },
        )
        assert ok.status_code == 200
        d = client.get(f"/api/v1/calibrations/history/{r2['calibracion_id']}", headers=_auth(admin_token)).json()
        assert d["model"]["is_obsolete"] is True and d["can_approve"] is False

    def test_management_sees_but_does_not_approve_or_upload(self, client, upload, cerete_network):
        r = upload()
        tok = _user("f6_gerencia", "gerencia")
        assert client.get(f"/api/v1/calibrations/history/{r['calibracion_id']}", headers=_auth(tok)).status_code == 200
        assert (
            client.get(f"/api/v1/calibrations/versions?network_id={cerete_network}", headers=_auth(tok)).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/calibrations/{r['calibracion_id']}/approve",
                headers=_auth(tok),
                json={"password": ADMIN_PASSWORD, "confirm_without_validation": True},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/calibrations/upload?network_id={cerete_network}",
                headers=_auth(tok),
                files={"file": ("x.csv", CSV.encode(), "text/csv")},
            ).status_code
            == 403
        )

    def test_unknown_network(self, client, admin_token, isolated_calibration):
        assert (
            client.post(
                "/api/v1/calibrations/upload?network_id=999999",
                headers=_auth(admin_token),
                files={"file": ("x.csv", CSV.encode(), "text/csv")},
            ).status_code
            == 404
        )
        assert (
            client.get("/api/v1/calibrations/versions?network_id=999999", headers=_auth(admin_token)).status_code == 404
        )

    def test_model_path_is_the_active_version(self, isolated_calibration, db):
        """F11: the path is the local copy of the active version of the model repository."""
        import hashlib

        from api.services.model_versions import ModelStore

        path = cal._get_inp_path("cerete")
        assert path is not None
        active = ModelStore(db).active_version("cerete")
        assert active is not None
        with open(path, "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == active.sha256


class TestDocumentationAdminOnly:
    ROUTES = ("/docs", "/redoc", "/openapi.json")

    def test_without_session_401_engineer_403_admin_200(self, client, admin_token):
        engineer = _user("f6_ingeniero_docs", "ingeniero")
        for path in self.ROUTES:
            client.cookies.clear()
            assert client.get(path).status_code == 401, path
            assert client.get(path, headers=_auth(engineer)).status_code == 403, path
            assert client.get(path, headers=_auth(admin_token)).status_code == 200, path
        schema = client.get("/openapi.json", headers=_auth(admin_token)).json()
        assert "/api/v1/calibrations/versions" in schema["paths"]

    def test_are_covered_by_the_cross_cutting_test(self):
        from tests.test_f02_access_security import _api_routes, _roles_of

        views = {r.path: r for _, r in _api_routes()}
        for path in self.ROUTES:
            assert path in views, f"{path} no está en el recorrido de F2"
            assert _roles_of(views[path].dependant) == {"admin"}

    def test_caddy_sends_them_to_the_api(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        line = next(ln for ln in caddy.splitlines() if ln.strip().startswith("@api path"))
        for path in self.ROUTES:
            assert path in line.split()


class TestLoginLockouts:
    USER = "f6_bloqueo"
    PASSWORD = "ClaveBloqueoF6!2026"

    @pytest.fixture(autouse=True)
    def _clean(self):
        cli = sessions.redis_client()
        for key in cli.scan_iter("aq:login:fallos:*"):
            cli.delete(key)
        yield
        for key in cli.scan_iter("aq:login:fallos:*"):
            cli.delete(key)

    def _login(self, client, key):
        return client.post("/api/v1/auth/login", data={"username": self.USER, "password": key})

    def test_correct_login_discounts_one_ip_failure(self, client):
        _user(self.USER, "ingeniero", self.PASSWORD)
        cli = sessions.redis_client()
        for _ in range(3):
            assert self._login(client, "incorrecta").status_code == 401
        ip_key = next(k for k in cli.scan_iter("aq:login:fallos:ip:*"))
        assert int(cli.get(ip_key)) == 3
        assert self._login(client, self.PASSWORD).status_code == 200
        assert int(cli.get(ip_key)) == 2
        assert self._login(client, self.PASSWORD).status_code == 200
        assert self._login(client, self.PASSWORD).status_code == 200
        assert cli.get(ip_key) is None  # it reaches 0 and is deleted

    def test_a_locked_counter_is_not_discounted(self):
        ip = "198.51.100.200"
        for i in range(sessions.LOGIN_MAX_FAILURES):
            sessions.record_login_failure(ip, f"f6_u{i}")
        assert sessions.discount_ip_failure(ip) == sessions.LOGIN_MAX_FAILURES
        assert sessions.login_lockout(ip, "x") > 0

    def test_admin_sees_and_lifts_the_lockout_and_it_is_logged(self, client, admin_token, db):
        ip = "198.51.100.201"
        for i in range(sessions.LOGIN_MAX_FAILURES):
            sessions.record_login_failure(ip, f"f6_v{i}")
        items = client.get("/api/v1/auth/lockouts", headers=_auth(admin_token)).json()
        row = next(c for c in items["counters"] if c["type"] == "ip" and c["value"] == ip)
        assert row["is_locked"] is True and row["remaining_seconds"] > 0
        assert items["max_failures"] == sessions.LOGIN_MAX_FAILURES

        r = client.post("/api/v1/auth/lockouts/unlock", headers=_auth(admin_token), json={"type": "ip", "value": ip})
        assert r.status_code == 200 and r.json()["previous_failures"] == sessions.LOGIN_MAX_FAILURES
        assert sessions.login_lockout(ip, "x") == 0
        b = db.execute(
            text("""SELECT resource, detail, username FROM access_logs
                               WHERE action = 'login_desbloqueado' ORDER BY id DESC LIMIT 1""")
        ).fetchone()
        assert b[0] == f"ip:{ip}" and b[1]["estaba_bloqueado"] is True and b[2] == "test_admin_75"
        # No counter: 404 (nothing new is recorded)
        assert (
            client.post(
                "/api/v1/auth/lockouts/unlock", headers=_auth(admin_token), json={"type": "ip", "value": ip}
            ).status_code
            == 404
        )

    def test_unlock_user_and_permissions(self, client, admin_token):
        for i in range(sessions.LOGIN_MAX_FAILURES):
            sessions.record_login_failure(f"203.0.113.{100 + i}", self.USER)
        assert sessions.login_lockout("192.0.2.1", self.USER) > 0
        engineer = _user("f6_ingeniero_bloq", "ingeniero")
        assert client.get("/api/v1/auth/lockouts", headers=_auth(engineer)).status_code == 403
        assert (
            client.post(
                "/api/v1/auth/lockouts/unlock",
                headers=_auth(engineer),
                json={"type": "usuario", "value": self.USER},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/auth/lockouts/unlock", headers=_auth(admin_token), json={"type": "otro", "value": "x"}
            ).status_code
            == 422
        )
        r = client.post(
            "/api/v1/auth/lockouts/unlock",
            headers=_auth(admin_token),
            json={"type": "usuario", "value": self.USER.upper()},
        )
        assert r.status_code == 200
        assert sessions.login_lockout("192.0.2.1", self.USER) == 0


class TestValidationThresholdsInAuditRules:
    def test_endpoint_returns_the_validation_thresholds(self, client, admin_token, cerete_network, db):
        rules = dict(
            db.execute(
                text("""SELECT code, max_value FROM audit_rules
                                         WHERE code LIKE 'VALIDACION_DELTA_%'""")
            ).fetchall()
        )
        assert set(rules) == {"VALIDACION_DELTA_ADVERTENCIA", "VALIDACION_DELTA_ALARMA"}
        r = client.get(
            f"/api/v1/network-elements/pressure-thresholds?network_id={cerete_network}", headers=_auth(admin_token)
        ).json()
        assert r["validation"]["warning"]["value"] == float(rules["VALIDACION_DELTA_ADVERTENCIA"])
        assert r["validation"]["alarm"]["value"] == float(rules["VALIDACION_DELTA_ALARMA"])
        assert r["validation"]["alarm"]["rule"] == "VALIDACION_DELTA_ALARMA"

    def test_changing_the_rule_changes_the_field_summary(self, db, cerete_network):
        """Inside a transaction that is rolled back: it leaves no rows or changed rules."""
        from api.services.field_measurements import metrics

        db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": cerete_network})
        db.execute(
            text("""INSERT INTO field_measurements (network_id, node_id, measured_at, pressure_mwc,
                                                        capture_type, instrument_code, delta_mwc)
                           SELECT :m, n.id, NOW() - make_interval(mins => (v.d * 10)::int), 20,
                                  'manometro_puntual', 'PRUEBA-F6', v.d
                           FROM (SELECT id FROM nodes WHERE network_id = :m ORDER BY id LIMIT 1) n,
                                (VALUES (1.0), (3.0), (6.0)) AS v(d)"""),
            {"m": cerete_network},
        )
        try:
            m = metrics(db, cerete_network)
            assert m["compared"] == 3
            assert m["validation_thresholds"]["warning"]["value"] == 2.0
            assert m["pct_within_warning"] == pytest.approx(33.3)  # |1|
            assert m["pct_within_alarm"] == pytest.approx(66.7)  # |1|, |3|
            db.execute(text("UPDATE audit_rules SET max_value = 4 WHERE code = 'VALIDACION_DELTA_ADVERTENCIA'"))
            assert metrics(db, cerete_network)["pct_within_warning"] == pytest.approx(66.7)
            db.execute(text("UPDATE audit_rules SET max_value = NULL WHERE code = 'VALIDACION_DELTA_ALARMA'"))
            assert metrics(db, cerete_network)["pct_within_alarm"] is None  # no value: "Sin datos"
        finally:
            db.rollback()

    def test_the_frontend_no_longer_has_fixed_thresholds(self):
        found_items = [
            str(p.relative_to(FRONT))
            for p in FRONT.rglob("*.ts*")
            if "CONFIANZA_DELTA_" in p.read_text(encoding="utf-8", errors="ignore")
        ]
        assert not found_items, f"Umbrales de validación fijos en el frontend: {found_items}"


class TestScreen:
    def test_view_and_link_in_the_bar(self):
        assert (FRONT / "app" / "(platform)" / "calibrations" / "page.tsx").exists()
        # F24b: the modules live in the launcher catalogue, which the top bar uses
        layer = FRONT / "components" / "layout"
        tb = (layer / "TopBar.tsx").read_text(encoding="utf-8")
        assert "groupsForRole" in tb and "<ModuleLauncher" in tb
        catalog = (layer / "modules.ts").read_text(encoding="utf-8")
        assert '{ path: "/calibrations", name: "Calibración"' in catalog

    def test_script_step_4_without_docs(self):
        g = (ROOT / "docs" / "piloto" / "GUION_DEMO_MINVIVIENDA.md").read_text(encoding="utf-8")
        table = next(ln for ln in g.splitlines() if ln.startswith("| 4 |"))
        assert "/calibrations" in table and "/docs" not in table
        step4 = g[g.index("## Paso 4") : g.index("## Paso 5")]
        assert "/docs" not in step4 and "/calibrations" in step4
