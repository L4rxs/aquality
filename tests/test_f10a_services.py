"""
F10a (closing): the business logic of the routers lives in `api/services/`.

Each service is tested directly, without going through HTTP: its rules raise `DomainError` with
the code, the message and the `error_code` the API used to return, and the RFC 9457 handler
answers them the same as the earlier `HTTPException`. Besides, no router goes over about 300
lines or runs its own SQL.
"""

from __future__ import annotations

import ast
import hashlib
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from starlette.requests import Request

from api.core import sessions
from api.core.database import SessionLocal
from api.core.errors import DomainError
from api.core.security import hash_password
from api.schemas.alerts import AlertCreate, AlertUpdate
from api.schemas.audit import RuleIn
from api.schemas.scenarios import ScenarioChangeCreate, ScenarioCreate
from api.services import (
    alerts,
    authentication,
    calibration,
    hydraulic_network,
    overview,
    remote_control,
    scenarios,
    visit_workflow,
    visits,
)
from api.services.audit import projects

PASSWORD = "ClaveF10a-123"
ROOT = Path(__file__).resolve().parents[1]
ROUTERS = ROOT / "src" / "api" / "routers"


def _request(ip: str = "10.9.8.7") -> Request:
    """Minimal request for the log (IP and route)."""
    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "server": ("prueba", 80),
            "path": "/api/v1/prueba",
            "query_string": b"",
            "headers": [],
            "client": (ip, 1234),
        }
    )


def _error(exc: pytest.ExceptionInfo[DomainError]) -> tuple[int, str, dict[str, Any]]:
    return exc.value.status, exc.value.detail, exc.value.extra


@pytest.fixture
def user(db) -> dict[str, Any]:
    """`ingeniero` user of each test (deleted at the end)."""
    name = f"f10a_{uuid.uuid4().hex[:8]}"
    role = db.execute(text("SELECT id FROM roles WHERE name = 'ingeniero'")).scalar()
    uid = db.execute(
        text("""
        INSERT INTO users (username, email, hashed_password, full_name, role_id, is_active)
        VALUES (:u, :e, :h, 'Prueba F10a', :r, TRUE) RETURNING id
    """),
        {"u": name, "e": f"{name}@prueba.local", "h": hash_password(PASSWORD), "r": role},
    ).scalar()
    db.commit()
    yield {"id": uid, "username": name, "email": f"{name}@prueba.local", "role_id": role}
    with SessionLocal() as s:
        for table, col in (
            ("scada_commands", "user_id"),
            ("scenarios", "created_by"),
            ("alerts", "created_by"),
        ):
            s.execute(text(f"DELETE FROM {table} WHERE {col} = :u"), {"u": uid})
        # Its rows of access_logs stay, with user_id in NULL (E0a)
        s.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
        s.commit()
    for key in sessions.redis_client().scan_iter("aq:login:fallos:*"):
        sessions.redis_client().delete(key)


# ─── Estructura: routers delgados ────────────────────────────────────────────


class TestThinRouters:
    @pytest.mark.parametrize("file", sorted(p.name for p in ROUTERS.glob("*.py") if p.name != "__init__.py"))
    def test_no_router_exceeds_about_300_lines(self, file: str) -> None:
        lines = len((ROUTERS / file).read_text(encoding="utf-8").splitlines())
        assert lines <= 330, f"{file} tiene {lines} líneas: su lógica va en api/services/"

    @pytest.mark.parametrize("file", sorted(p.name for p in ROUTERS.glob("*.py")))
    def test_no_router_has_sql(self, file: str) -> None:
        """E0i3: the SQL goes in ``api/services/``; no router calls ``text()`` or runs queries."""
        tree = ast.parse((ROUTERS / file).read_text(encoding="utf-8"))
        importados = {
            alias.name
            for n in ast.walk(tree)
            if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] == "sqlalchemy"
            for alias in n.names
        }
        assert "text" not in importados, f"{file} importa sqlalchemy.text: su SQL va en un servicio"
        calls = [
            f"{file}:{n.lineno}"
            for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            and (n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", ""))
            in {"text", "execute", "exec_driver_sql"}
        ]
        assert calls == [], f"SQL en routers: {calls}"

    def test_services_do_not_depend_on_fastapi(self) -> None:
        new_items = [
            "scenarios",
            "calibration",
            "remote_control",
            "hydraulic_network",
            "authentication",
            "alerts",
            "overview",
            "visit_workflow",
            "audit/projects",
            "reports",
            "async_tasks",
            "simulations",
            "networks",
        ]
        for name in new_items:
            source = (ROOT / "src" / "api" / "services" / f"{name}.py").read_text(encoding="utf-8")
            assert "from fastapi" not in source and "HTTPException" not in source, name

    def test_new_services_in_strict_mypy(self) -> None:
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        for module in ("api.core.errors", "api.services.scenarios", "api.services.authentication"):
            assert f'"{module}"' in pyproject


# ─── Domain error → RFC 9457 ─────────────────────────────────────────────────


class TestDomainError:
    def test_same_response_as_an_httpexception_with_dictionary_detail(self, client, admin_token) -> None:
        r = client.get("/api/v1/scenarios/999999999", headers={"Authorization": f"Bearer {admin_token}"})
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("application/problem+json")
        body = r.json()
        assert body["detail"] == "Escenario con id=999999999 no encontrado"
        assert body["error_code"] == "SCENARIO_NOT_FOUND"
        assert body["title"] == "No encontrado"
        assert body["instance"] == "/api/v1/scenarios/999999999"

    def test_keeps_headers(self) -> None:
        exc = DomainError(429, "Espere", headers={"Retry-After": "30"}, error_code="X")
        assert exc.headers == {"Retry-After": "30"} and exc.extra == {"error_code": "X"} and str(exc) == "Espere"

    def test_plan_error_is_a_domain_error(self) -> None:
        e = visits.PlanError("El plan está cerrado", 409)
        assert isinstance(e, DomainError) and e.status == 409 and e.http_status == 409
        assert visits.PlanError("x").status == 422


# ─── Escenarios ──────────────────────────────────────────────────────────────


class TestScenarioService:
    def test_type_outside_the_allow_list(self) -> None:
        with pytest.raises(DomainError) as exc:
            scenarios.validate_changes([ScenarioChangeCreate(type="volar", element_id="P1")])
        status, detail, extra = _error(exc)
        assert status == 400 and "volar" in detail
        assert extra["error_code"] == "SCENARIO_INVALID_MOD_TYPE" and extra["valid_types"] == scenarios.VALID_TYPES

    @pytest.mark.parametrize(
        ("kind", "parameter"),
        [
            ("cambiar_diametro", "diameter_mm"),
            ("cambiar_rugosidad", "roughness"),
            ("agregar_demanda", "demand_ls"),
            ("cambiar_elevacion", "elevation_m"),
        ],
    )
    def test_required_parameter_by_type(self, kind: str, parameter: str) -> None:
        with pytest.raises(DomainError) as exc:
            scenarios.validate_changes([ScenarioChangeCreate(type=kind, element_id="P1")])
        status, detail, extra = _error(exc)
        assert status == 400 and parameter in detail
        assert extra["error_code"] == "SCENARIO_MISSING_PARAM" and parameter in extra["example"]
        scenarios.validate_changes([ScenarioChangeCreate(type=kind, element_id="P1", parameters=extra["example"])])

    def test_unknown_network(self, db, user) -> None:
        data = ScenarioCreate(
            name="Prueba",
            network_code="no_existe",
            changes=[ScenarioChangeCreate(type="x", element_id="1")],
        )
        with pytest.raises(DomainError) as exc:
            scenarios.create(db, data, user)
        assert exc.value.status == 404 and exc.value.extra["error_code"] == "SCENARIO_RED_NOT_FOUND"

    def test_cycle_create_list_detail_and_delete(self, db, user) -> None:
        data = ScenarioCreate(
            name="Cierre de prueba F10a",
            network_code="cerete",
            changes=[
                ScenarioChangeCreate(type="cerrar_valvula", element_id="P1"),
                ScenarioChangeCreate(type="agregar_demanda", element_id="N1", parameters={"demand_ls": 2.5}),
            ],
        )
        created = scenarios.create(db, data, user)
        assert created["status"] == "borrador" and created["change_count"] == 2
        eid = created["id"]

        listing = scenarios.list_items(db, "cerete", "borrador", 100)
        assert any(e["id"] == eid and e["change_count"] == 2 for e in listing)

        detail = scenarios.detail(db, eid)
        assert detail["results"] is None and detail["results_summary"] is None
        assert detail["changes"][1]["parameters"] == {"demand_ls": 2.5}

        db.execute(text("UPDATE scenarios SET status = 'simulando' WHERE id = :i"), {"i": eid})
        db.commit()
        with pytest.raises(DomainError) as exc:
            scenarios.enqueue_simulation(db, eid, user)
        assert exc.value.status == 400 and exc.value.extra["estado_actual"] == "simulando"
        with pytest.raises(DomainError) as exc:
            scenarios.remove(db, eid, user)
        assert exc.value.extra["error_code"] == "SCENARIO_SIMULATING"

        db.execute(text("UPDATE scenarios SET status = 'borrador' WHERE id = :i"), {"i": eid})
        db.commit()
        scenarios.remove(db, eid, user)
        with pytest.raises(DomainError) as exc:
            scenarios.detail(db, eid)
        assert exc.value.status == 404

    def test_pipes_for_shutdown_without_limit_and_only_pipes(self, db) -> None:
        fc = scenarios.pipes_for_shutdown(db, 1)
        expected_items = db.execute(
            text("SELECT COUNT(*) FROM pipes WHERE network_id = 1 AND is_active AND COALESCE(type,'pipe') = 'pipe'")
        ).scalar()
        assert fc["count"] == expected_items == len(fc["features"])
        with pytest.raises(DomainError) as exc:
            scenarios.pipes_for_shutdown(db, 99999999)
        assert exc.value.status == 404

    def test_shutdown_validates_the_pipe(self, db, user) -> None:
        with pytest.raises(DomainError) as exc:
            scenarios.enqueue_shutdown(db, 1, "NO_EXISTE", user)
        assert exc.value.status == 404 and "NO_EXISTE" in exc.value.detail
        pump = db.execute(text("SELECT id FROM pipes WHERE network_id = 1 AND type = 'pump' LIMIT 1")).scalar()
        with pytest.raises(DomainError) as exc:
            scenarios.enqueue_shutdown(db, 1, pump, user)
        assert exc.value.status == 400 and "no es una tubería" in exc.value.detail


# ─── Calibration ─────────────────────────────────────────────────────────────

CSV_OK = b"conexion_id,periodo_mes,periodo_ano,consumo_m3\nA,1,2025,10\nB,1,2025,-1\nC,1,2025,\n"


class TestCalibrationService:
    @pytest.mark.parametrize(
        ("name", "content", "code"),
        [
            ("datos.xlsx", CSV_OK, "CALIBRATION_CSV_INVALID_EXT"),
            ("datos.csv", b"", "CALIBRATION_CSV_EMPTY"),
            ("datos.csv", "conexion_id,periodo_mes\nÑandú,1\n".encode("latin-1"), "CALIBRATION_CSV_ENCODING"),
            ("datos.csv", b"a,b\n1,2\n", "CALIBRATION_CSV_MISSING_COLS"),
            (
                "datos.csv",
                b"conexion_id,periodo_mes,periodo_ano,consumo_m3\nA,1,2025,-3\n",
                "CALIBRATION_CSV_NO_VALID_ROWS",
            ),
        ],
    )
    def test_csv_rejected(self, name: str, content: bytes, code: str) -> None:
        with pytest.raises(DomainError) as exc:
            calibration.validate_csv(name, content)
        assert exc.value.status == 400 and exc.value.extra["error_code"] == code and exc.value.extra["suggestion"]

    def test_valid_csv_counts_discarded_rows(self) -> None:
        csv = calibration.validate_csv("Facturacion.CSV", CSV_OK)
        assert (csv.original_rows, csv.valid_rows) == (3, 1) and csv.content == CSV_OK

    def test_network_by_id_or_by_code(self, db) -> None:
        by_id = calibration.network(db, 1, "ignorado")
        assert by_id is not None and by_id["code"] == "cerete"
        assert calibration.network(db, None, "cerete") == by_id
        assert calibration.network(db, 99999999, "cerete") is None

    def test_unknown_network_history_is_empty(self, db) -> None:
        assert calibration.history(db, None, "no_existe", 10) == {
            "network": "no_existe",
            "network_id": None,
            "total": 0,
            "calibrations": [],
        }

    def test_unknown_detail_and_versions(self, db) -> None:
        with pytest.raises(DomainError) as exc:
            calibration.detail(db, 999999999)
        assert exc.value.extra["error_code"] == "CALIBRATION_NOT_FOUND"
        with pytest.raises(DomainError) as exc:
            calibration.versions(db, 99999999)
        assert exc.value.status == 404

    def test_versions_with_the_sha_of_the_active_model(self, db) -> None:
        v = calibration.versions(db, 1)
        path = ROOT / "epanet" / "modelos" / "cerete" / "red_activa.inp"
        assert v["active_model"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert calibration.active_sha("cerete") == v["active_model"]["sha256"]

    def test_unknown_network_when_enqueueing(self, db, user) -> None:
        csv = calibration.validate_csv("a.csv", CSV_OK)
        with pytest.raises(DomainError) as exc:
            calibration.enqueue_pipeline(db, csv, 99999999, "cerete", user)
        assert exc.value.detail == "La red 99999999 no existe"
        assert exc.value.extra["error_code"] == "CALIBRATION_RED_NOT_FOUND"

    def test_approving_an_unknown_one_answers_the_approval_code(self, db, user) -> None:
        with pytest.raises(DomainError) as exc:
            calibration.approve(db, 999999999, user, False, None, PASSWORD)
        assert exc.value.status == 404


# ─── Telecontrol ─────────────────────────────────────────────────────────────


class TestRemoteControlService:
    def test_without_confirmation_or_unknown_network(self, db, user) -> None:
        with pytest.raises(DomainError) as exc:
            remote_control.submit(db, "V1", "closed", False, "cerete", user)
        assert exc.value.extra["error_code"] == "SCADA_NOT_CONFIRMED"
        with pytest.raises(DomainError) as exc:
            remote_control.submit(db, "V1", "closed", True, "no_existe", user)
        assert exc.value.status == 404 and exc.value.extra["error_code"] == "SCADA_RED_NOT_FOUND"

    def test_submitting_records_the_order(self, db, user) -> None:
        order = remote_control.submit(db, "VALVULA_F10A", "closed", True, "cerete", user)
        row = db.execute(
            text("SELECT valve_id, requested_status, user_id FROM scada_commands WHERE id = :i"),
            {"i": order["command_id"]},
        ).fetchone()
        assert tuple(row) == ("VALVULA_F10A", "closed", user["id"]) and order["created_at"]

    def test_order_cycle(self, db, user) -> None:
        # It is recorded without enqueuing: the real worker would simulate it in parallel
        cid = db.execute(
            text("""
            INSERT INTO scada_commands (valve_id, requested_status, status, user_id, network_id, created_at)
            VALUES ('VALVULA_F10A', 'closed', 'pendiente_simulacion', :u, 1, NOW()) RETURNING id
        """),
            {"u": user["id"]},
        ).scalar()
        db.commit()
        detail = remote_control.get(db, cid)
        assert detail["valve_id"] == "VALVULA_F10A" and detail["requested_status"] == "closed"
        assert any(c["id"] == cid for c in remote_control.list_items(db, "cerete", None, 100))

        with pytest.raises(DomainError) as exc:
            remote_control.approve(db, cid, user, PASSWORD)
        assert exc.value.status == 400 and exc.value.extra["error_code"] == "SCADA_INVALID_STATE"

        db.execute(text("UPDATE scada_commands SET status = 'simulacion_exitosa' WHERE id = :i"), {"i": cid})
        db.commit()
        assert remote_control.approve(db, cid, user, PASSWORD) == {
            "command_id": cid,
            "valve_id": "VALVULA_F10A",
            "requested_status": "closed",
        }
        order = remote_control.get(db, cid)
        assert order["status"] == "orden_registrada" and order["recorded_at"]
        approver = db.execute(text("SELECT approved_by FROM scada_commands WHERE id = :i"), {"i": cid}).scalar()
        assert approver == user["id"]
        with pytest.raises(DomainError) as exc:
            remote_control.reject(db, cid, "Ya no aplica", user)
        assert exc.value.status == 400 and "estado final" in exc.value.detail

    def test_unknown(self, db, user) -> None:
        with pytest.raises(DomainError) as exc:
            remote_control.get(db, 999999999)
        assert exc.value.extra["error_code"] == "SCADA_CMD_NOT_FOUND"
        with pytest.raises(DomainError):
            remote_control.reject(db, 999999999, "motivo", user)

    def test_websocket_summary(self, db) -> None:
        data = remote_control.real_time_data(db, 1)
        assert data["type"] == "scada_update" and data["network_id"] == 1
        assert isinstance(data["pending_commands"], int) and isinstance(data["active_alerts"], int)


# ─── Hydraulic network ───────────────────────────────────────────────────────


class TestHydraulicNetworkService:
    def test_confidence_levels(self) -> None:
        assert hydraulic_network.confidence_levels("3, 1,1,") == [1, 3]
        for bad in ("a", "4", "-1"):
            with pytest.raises(DomainError) as exc:
                hydraulic_network.confidence_levels(bad)
            assert exc.value.status == 400

    def test_nodes_with_confidence(self, db) -> None:
        fc = hydraulic_network.nodes(db, 1, None, 5000, 0)
        active_ones = db.execute(text("SELECT COUNT(*) FROM nodes WHERE network_id = 1 AND is_active")).scalar()
        assert fc["count"] == active_ones
        props = fc["features"][0]["properties"]
        assert 0 <= props["level"] <= 3 and isinstance(props["confidence_computed"], bool)

    def test_invalid_link_type(self, db) -> None:
        with pytest.raises(DomainError) as exc:
            hydraulic_network.pipes(db, 1, None, "pipe,tubo", 10)
        assert exc.value.status == 400 and "tubo" in exc.value.detail

    def test_actual_initial_status_of_the_pumps(self, db) -> None:
        fc = hydraulic_network.pipes(db, 1, None, "pump", 100)
        assert fc["count"] >= 1
        assert all(f["properties"]["initial_status"] in ("open", "closed") for f in fc["features"])
        assert hydraulic_network.initial_link_statuses(db, {"no_existe"}) == {}

    def test_unknown_series_and_node(self, db) -> None:
        with pytest.raises(DomainError) as exc:
            hydraulic_network.node_series(db, 1, "NO_EXISTE", 24)
        assert exc.value.detail == "Nodo 'NO_EXISTE' no existe en la red 1"
        with pytest.raises(DomainError):
            hydraulic_network.node(db, "NO_EXISTE")

    def test_model_for_download_with_its_sha(self, db) -> None:
        path, sha = hydraulic_network.model_for_download(db, 1)
        assert path == hydraulic_network.model_path(db, "cerete")
        assert sha == hashlib.sha256(path.read_bytes()).hexdigest()
        with pytest.raises(DomainError) as exc:
            hydraulic_network.model_for_download(db, 99999999)
        assert exc.value.status == 404

    def test_require_network(self, db) -> None:
        hydraulic_network.require_network(db, 1)
        with pytest.raises(DomainError) as exc:
            hydraulic_network.require_network(db, 99999999, "Red hidráulica no encontrada")
        assert exc.value.detail == "Red hidráulica no encontrada"


# ─── Authentication ──────────────────────────────────────────────────────────


class TestAuthenticationService:
    def test_correct_and_failed_login(self, db, user) -> None:
        req = _request("10.9.8.1")
        u, tokens = authentication.log_in(db, req, f"  {user['username']} ", "ClaveF10a-123")
        assert u["id"] == user["id"] and tokens["access_token"] and tokens["refresh_token"]
        with pytest.raises(DomainError) as exc:
            authentication.log_in(db, req, user["username"], "otra-clave")
        assert exc.value.status == 401 and exc.value.headers == {"WWW-Authenticate": "Bearer"}

    def test_lockout_at_the_maximum_failures(self, db, user) -> None:
        req = _request("10.9.8.2")
        for _ in range(sessions.LOGIN_MAX_FAILURES - 1):
            with pytest.raises(DomainError) as exc:
                authentication.log_in(db, req, user["username"], "mala")
            assert exc.value.status == 401
        with pytest.raises(DomainError) as exc:
            authentication.log_in(db, req, user["username"], "mala")
        assert exc.value.status == 429 and int(exc.value.headers["Retry-After"]) > 0
        # Locked even though the password is right
        with pytest.raises(DomainError) as exc:
            authentication.log_in(db, req, user["username"], "ClaveF10a-123")
        assert exc.value.status == 429

    def test_refresh_rotates_and_is_not_reused(self, db, user) -> None:
        req = _request("10.9.8.3")
        _, tokens = authentication.log_in(db, req, user["username"], "ClaveF10a-123")
        new_items = authentication.renew(db, req, tokens["refresh_token"])
        assert new_items["refresh_token"] != tokens["refresh_token"]
        with pytest.raises(DomainError) as exc:
            authentication.renew(db, req, tokens["refresh_token"])
        assert exc.value.status == 401
        for raw in (None, "no-es-un-jwt", tokens["access_token"]):
            with pytest.raises(DomainError) as exc:
                authentication.renew(db, req, raw)
            assert exc.value.status == 401

    def test_log_out(self, db, user) -> None:
        req = _request("10.9.8.4")
        with pytest.raises(DomainError) as exc:
            authentication.log_out(req, None, None)
        assert exc.value.detail == "No hay sesión activa"
        _, tokens = authentication.log_in(db, req, user["username"], "ClaveF10a-123")
        authentication.log_out(req, None, tokens["refresh_token"])
        with pytest.raises(DomainError):
            authentication.renew(db, req, tokens["refresh_token"])

    def test_profile_and_password_change(self, db, user) -> None:
        req = _request("10.9.8.5")
        profile = authentication.profile(db, user["id"])
        assert profile["role_name"] == "ingeniero" and "hashed_password" not in profile
        with pytest.raises(DomainError) as exc:
            authentication.profile(db, 999999999)
        assert exc.value.status == 404
        with pytest.raises(DomainError) as exc:
            authentication.change_password(db, req, user, "incorrecta", "NuevaClave-456")
        assert exc.value.status == 400
        r = authentication.change_password(db, req, user, "ClaveF10a-123", "NuevaClave-456")
        assert r["user_id"] == user["id"]
        authentication.log_in(db, req, user["username"], "NuevaClave-456")

    def test_unlock_and_access_log(self, db, user) -> None:
        req = _request("10.9.8.6")
        with pytest.raises(DomainError) as exc:
            authentication.unlock(req, user, "ip", "10.255.255.254")
        assert exc.value.status == 404
        with pytest.raises(DomainError):
            authentication.log_in(db, req, user["username"], "mala")
        r = authentication.unlock(req, user, "ip", " 10.9.8.6 ")
        assert r == {"type": "ip", "value": "10.9.8.6", "previous_failures": 1, "unlocked": True}
        accesses = authentication.accesses(db, 10, "login_desbloqueado", user["id"])
        assert accesses["total"] >= 1 and accesses["data"][0]["resource"] == "ip:10.9.8.6"
        assert authentication.lockouts(user)["max_failures"] == sessions.LOGIN_MAX_FAILURES


# ─── Alerts, audit, overview and visits ──────────────────────────────────────


class TestRemainingServices:
    def test_alerts_create_acknowledge_and_not_twice(self, db, user) -> None:
        node = db.execute(text("SELECT id FROM nodes WHERE network_id = 1 LIMIT 1")).scalar()
        a = alerts.create(
            db,
            AlertCreate(node_id=node, type="presion_baja", severity="warning", description="Prueba de servicio F10a"),
            user,
        )
        assert a["created_by"] == user["username"]
        assert alerts.detail(db, a["id"])["type"] == "presion_baja"
        r = alerts.attend(db, a["id"], AlertUpdate(suggested_action="Revisar"), user)
        assert r["alert_id"] == a["id"]
        with pytest.raises(DomainError) as exc:
            alerts.attend(db, a["id"], AlertUpdate(), user)
        assert exc.value.status == 400 and "YA fue atendida" in exc.value.detail
        with pytest.raises(DomainError):
            alerts.detail(db, 999999999)

    def test_alerts_filters_and_total(self, db) -> None:
        r = alerts.list_items(
            db, severity=None, kind=None, acknowledged=None, network_id=1, active=None, source=None, limit=5, offset=0
        )
        total = db.execute(text("SELECT COUNT(*) FROM alerts WHERE network_id = 1")).scalar()
        assert r["total"] == total and len(r["alerts"]) <= 5

    def test_audit_rules_and_verification(self, db) -> None:
        for body, message in (
            (RuleIn(min_value=5, max_value=1, confirmation_status="confirmado"), "mayor"),
            (RuleIn(confirmation_status="confirmado"), "sin valor"),
            (RuleIn(min_value=-1, confirmation_status="pendiente_revision_ingeniero"), "negativos"),
        ):
            with pytest.raises(DomainError) as exc:
                projects.update_rule(db, "P_MIN", body, 1)
            assert exc.value.status == 422 and message in exc.value.detail
        with pytest.raises(DomainError) as exc:
            projects.update_rule(db, "NO_EXISTE", RuleIn(min_value=1, confirmation_status="confirmado"), 1)
        assert exc.value.status == 404
        with pytest.raises(DomainError) as exc:
            projects.verify(db, "abc")
        assert exc.value.status == 400
        with pytest.raises(DomainError) as exc:
            projects.verify(db, "0" * 64)
        assert exc.value.status == 404
        with pytest.raises(DomainError):
            projects.project(db, 999999999)

    def test_public_run_only_public_fields(self) -> None:
        run = {c: c for c in projects.PUBLIC_RUN_FIELDS} | {"pdf_path": "/secreto", "started_at": None}
        out = projects.public_run(run)
        assert "pdf_path" not in out and out["started_at"] is None and out["completed_at"] is None

    def test_overview_panel(self, db) -> None:
        t = overview.dashboard(db, 1)
        assert isinstance(t["no_data"], bool) and t["epanet_model"]["nodes"] >= 1
        assert t["ai"]["detection_available"] in (True, False)
        line = overview.timeline(db, 1, 2)
        assert len(line["events"]) <= 2
        assert [e["timestamp"] for e in line["events"]] == sorted(
            (e["timestamp"] for e in line["events"]), reverse=True
        )

    def test_visits_sheet_of_an_unknown_plan(self, db, user) -> None:
        with pytest.raises(visits.PlanError) as exc:
            visit_workflow.pdf_sheet(db, _request(), 999999999, None, 7, user)
        assert exc.value.status == 404
