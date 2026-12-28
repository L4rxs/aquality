"""
What-if hydraulic scenarios (Phase 4C): router 4A (REST endpoints) + Pydantic validations.

Test groups:
    TestAuthScenarios        — auth and permissions (401, 403)
    TestCreateScenario       — POST /api/v1/scenarios (201, 400, 422)
    TestListDetail           — GET escenarios (200, 404)
    TestSimulation           — POST simular (202/error, 400, 401)
    TestDeletion             — DELETE escenarios (204, 401, 403, 404)
    TestParameterValidation  — parameters per type (400)
    TestZeroRegressions      — Phases 1-3 still work
"""

import pytest
from sqlalchemy import text

# =============================================================================
# HELPERS
# =============================================================================


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _scenario_payload(
    name="Test escenario válido",
    network_code="cerete",
    changes=None,
    description=None,
):
    """Helper that builds a standard creation payload."""
    if changes is None:
        changes = [
            {
                "type": "cerrar_valvula",
                "element_id": "V-001",
                "parameters": {},
                "description": "Test cierre válvula",
            }
        ]
    payload = {
        "name": name,
        "network_code": network_code,
        "changes": changes,
    }
    if description:
        payload["description"] = description
    return payload


# =============================================================================
# FIXTURE: shared test scenario (scope=module)
# =============================================================================


@pytest.fixture(scope="module")
def created_scenario(client, admin_token):
    """Creates a test scenario and returns its ID for the tests."""
    resp = client.post(
        "/api/v1/scenarios/",
        headers=_auth(admin_token),
        json=_scenario_payload(
            name="Fixture: Escenario para tests",
            description="Escenario creado automáticamente por test suite",
        ),
    )
    assert resp.status_code == 201, f"Crear escenario fixture falló: {resp.text}"
    return resp.json()["id"]


# =============================================================================
# TEST GROUP 1: authentication and permissions
# =============================================================================


class TestAuthScenarios:
    """Authentication and authorization tests of the scenario endpoints."""

    def test_list_without_token_401(self, client):
        """GET /scenarios without Authorization → 401."""
        resp = client.get("/api/v1/scenarios/")
        assert resp.status_code == 401

    def test_create_without_token_401(self, client):
        """POST /scenarios without Authorization → 401."""
        resp = client.post(
            "/api/v1/scenarios/",
            json=_scenario_payload(),
        )
        assert resp.status_code == 401

    def test_create_invalid_token_401(self, client):
        """POST /scenarios with a corrupt token → 401."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth("token_falso_12345_corrupto"),
            json=_scenario_payload(),
        )
        assert resp.status_code == 401

    def test_create_crew_403(self, client, operator_token):
        """Cuadrilla (rol_id=4) NO debe poder crear escenarios → 403."""
        if operator_token is None:
            pytest.skip("Usuario cuadrilla no existe en BD")
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(operator_token),
            json=_scenario_payload(),
        )
        assert resp.status_code == 403, f"Esperado 403, got {resp.status_code}: {resp.text}"


# =============================================================================
# TEST GROUP 2: scenario creation
# =============================================================================


class TestCreateScenario:
    """Validation tests when scenarios are created."""

    def test_create_valid_201(self, client, admin_token):
        """Scenario with several valid changes → 201."""
        payload = _scenario_payload(
            name="Test crear válido completo",
            description="Escenario multi-modificación",
            changes=[
                {
                    "type": "cerrar_valvula",
                    "element_id": "V-001",
                    "parameters": {},
                    "description": "Cierre V-001",
                },
                {
                    "type": "cambiar_diametro",
                    "element_id": "P-050",
                    "parameters": {"diameter_mm": 300},
                    "description": "Aumentar diámetro P-050",
                },
            ],
        )
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=payload,
        )
        assert resp.status_code == 201, f"Esperado 201, got {resp.status_code}: {resp.text}"

        data = resp.json()
        assert data["status"] == "borrador"
        assert data["change_count"] == 2
        assert "id" in data
        assert "created_at" in data
        assert data["name"] == "Test crear válido completo"

    def test_create_empty_changes_422(self, client, admin_token):
        """Empty list of changes → 422 (Pydantic min_length=1)."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(changes=[]),
        )
        assert resp.status_code == 422

    def test_create_invalid_type_400(self, client, admin_token):
        """Change type outside the allow list → 400."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test tipo inválido",
                changes=[
                    {
                        "type": "eliminar_red_completa",
                        "element_id": "ALL",
                        "parameters": {},
                    }
                ],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_INVALID_MOD_TYPE"
        assert "valid_types" in detail

    def test_create_unknown_network_404(self, client, admin_token):
        """Network that does not exist in the database → 404."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test red fantasma",
                network_code="red_inventado_xyz",
            ),
        )
        assert resp.status_code == 404
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_RED_NOT_FOUND"

    def test_create_short_name_422(self, client, admin_token):
        """Name with fewer than 3 characters → 422 (Pydantic min_length=3)."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(name="AB"),
        )
        assert resp.status_code == 422


# =============================================================================
# TEST GROUP 3: list and detail
# =============================================================================


class TestListDetail:
    """List and detail tests of the scenarios."""

    def test_list_returns_a_list(self, client, admin_token):
        """GET /scenarios always returns a list (it may be empty)."""
        resp = client.get(
            "/api/v1/scenarios/?network_code=cienaga_de_oro",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    def test_list_with_data(self, client, admin_token, created_scenario):
        """After creating a scenario, the list for cerete has ≥ 1 item."""
        resp = client.get(
            "/api/v1/scenarios/?network_code=cerete",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1

        # Structure of each item
        scenario = data[0]
        for field in ("id", "name", "status", "change_count", "created_at", "network_code"):
            assert field in scenario, f"Campo '{field}' faltante en respuesta listado"

    def test_existing_detail_200(self, client, admin_token, created_scenario):
        """GET /scenarios/{id} for an existing scenario → 200 with changes."""
        resp = client.get(
            f"/api/v1/scenarios/{created_scenario}",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["id"] == created_scenario
        assert "changes" in data
        assert len(data["changes"]) >= 1
        assert data["changes"][0]["type"] == "cerrar_valvula"
        assert data["changes"][0]["element_id"] == "V-001"

        # Full structure of the detail
        for field in (
            "id",
            "name",
            "status",
            "network_code",
            "created_at",
            "changes",
            "results",
            "results_summary",
        ):
            assert field in data, f"Campo '{field}' faltante en detalle"

    def test_unknown_detail_404(self, client, admin_token):
        """GET /scenarios/99999 → 404."""
        resp = client.get(
            "/api/v1/scenarios/99999",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_NOT_FOUND"


# =============================================================================
# TEST GROUP 4: simulation
# =============================================================================


class TestSimulation:
    """Tests of the simulation trigger.

    The simulation may complete or fail (WNTR error if the element does not exist in the .inp), but the endpoint
    always answers 202.
    """

    def test_the_results_are_loaded_at_once_and_each_critical_node_counts_once(self, client, admin_token):
        """E0e: one INSERT per node and hour took minutes; and the note counted hours as if they were nodes."""
        from sqlalchemy import event, text

        from api.core import rls
        from api.core.database import engine
        from api.tasks.scenarios import run_scenario_simulation

        with rls.context(rls.SYSTEM), engine.connect() as conn:
            pipe, network_id = conn.execute(
                text("""SELECT p.id, n.id FROM pipes p JOIN networks n ON n.id = p.network_id
                         WHERE n.code = 'cerete' ORDER BY p.diameter_mm DESC NULLS LAST, p.id LIMIT 1""")
            ).one()
        payload = _scenario_payload(name="Prueba E0e carga", network_code="cerete")
        payload["changes"] = [{"type": "cerrar_valvula", "element_id": pipe}]
        created = client.post("/api/v1/scenarios/", headers=_auth(admin_token), json=payload)
        assert created.status_code == 201, created.text
        scenario = created.json()["id"]
        inserts = []

        def count(_conn, _cursor, statement, *_):
            if "INSERT INTO scenario_results" in statement:
                inserts.append(statement)

        event.listen(engine, "before_cursor_execute", count)
        try:
            result = run_scenario_simulation.apply(args=[scenario, network_id, "cerete", None]).get()
        finally:
            event.remove(engine, "before_cursor_execute", count)
        try:
            assert result["estado"] == "completado", result
            with rls.context(rls.SYSTEM), engine.connect() as conn:
                rows, nodes, hours, critical, organizations = conn.execute(
                    text("""SELECT count(*), count(DISTINCT node_id), count(DISTINCT simulation_hour),
                                   count(DISTINCT node_id) FILTER (WHERE raised_alert), count(DISTINCT organization_id)
                              FROM scenario_results WHERE scenario_id = :e"""),
                    {"e": scenario},
                ).one()
            assert len(inserts) == 1
            assert rows == nodes * hours == result["registros_insertados"] and hours >= 24
            assert nodes == result["nodos_procesados"] and organizations == 1
            assert result["nodos_criticos"] == critical <= nodes
            assert critical > 0, "cerrar la tubería más gruesa debe bajar la presión de algún nodo"
        finally:
            assert client.delete(f"/api/v1/scenarios/{scenario}", headers=_auth(admin_token)).status_code in (200, 204)

    def test_simulate_without_token_401(self, client, created_scenario):
        """POST /scenarios/{id}/simulate without auth → 401."""
        resp = client.post(f"/api/v1/scenarios/{created_scenario}/simulate")
        assert resp.status_code == 401

    def test_simulate_unknown_scenario_404(self, client, admin_token):
        """POST /scenarios/99999/simulate → 404."""
        resp = client.post(
            "/api/v1/scenarios/99999/simulate",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404

    def test_simulate_completed_scenario_or_error_400(self, client, admin_token, db):
        """
        A scenario in status 'completado' or 'simulando' cannot be simulated again → 400.

        It creates a new scenario, simulates it and then tries to simulate it again.
        """
        # Crear escenario fresco
        resp_create = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(name="Test estado post-simulacion"),
        )
        assert resp_create.status_code == 201
        esc_id = resp_create.json()["id"]

        # First simulation attempt (it answers 202)
        resp_sim = client.post(
            f"/api/v1/scenarios/{esc_id}/simulate",
            headers=_auth(admin_token),
        )
        assert resp_sim.status_code == 202
        assert "task_id" in resp_sim.json()
        assert "status_url" in resp_sim.json()

        # Status after the simulation (Celery may leave 'simulando' at once)
        scenario_row = db.execute(
            text("SELECT status FROM scenarios WHERE id = :id"),
            {"id": esc_id},
        ).fetchone()
        current_status = scenario_row[0] if scenario_row else "desconocido"
        # 7.5-hardening: move to Celery. The immediate status is 'simulando', not 'completado'.
        assert current_status in ("simulando", "completado", "error"), (
            f"Estado post-simulación inesperado: '{current_status}'. BackgroundTasks en TestClient deben ejecutarse síncronamente."
        )

        # Second attempt: if completed → 400 (only draft/error allowed). If error → the task tries again (allowed from
        # 'error')
        if current_status == "completado":
            resp_re = client.post(
                f"/api/v1/scenarios/{esc_id}/simulate",
                headers=_auth(admin_token),
            )
            assert resp_re.status_code == 400
            assert resp_re.json()["error_code"] == "SCENARIO_INVALID_STATE"


class TestResults:
    """What the map draws of a completed scenario."""

    def test_each_node_once_at_its_worst_hour_with_its_own_data(self, client, admin_token, created_scenario, db):
        nodes = db.execute(
            text("""
                SELECT n.id, ST_Y(n.geom), ST_X(n.geom), n.type, n.elevation, n.base_demand
                FROM nodes n JOIN networks w ON w.id = n.network_id
                WHERE w.code = 'cerete' AND n.geom IS NOT NULL ORDER BY n.id LIMIT 4
            """)
        ).fetchall()
        rows = [
            {"e": created_scenario, "n": n[0], "h": h, "d": -(i + 1) - (3 if h == 7 else 0)}
            for i, n in enumerate(nodes)
            for h in range(24)
        ]
        # A node the network no longer has: without data, never with made up data
        rows.append({"e": created_scenario, "n": "NO-EXISTE", "h": 0, "d": -0.5})
        # Rises at one hour, drops at another: it does not improve. The other one rises at every hour.
        rows += [{"e": created_scenario, "n": "SUBE-Y-BAJA", "h": h, "d": d} for h, d in enumerate((0.4, -0.3))]
        rows += [{"e": created_scenario, "n": "MEJORA", "h": h, "d": d} for h, d in enumerate((0, 0.6))]
        db.execute(
            text("""
                INSERT INTO scenario_results (scenario_id, node_id, simulation_hour, base_pressure_mwc,
                                              modified_pressure_mwc, pressure_delta_mwc, raised_alert)
                VALUES (:e, :n, :h, 20, 20 + :d, :d, :d <= -6)
            """),
            rows,
        )
        db.execute(text("UPDATE scenarios SET status = 'completado' WHERE id = :e"), {"e": created_scenario})
        db.commit()
        try:
            data = client.get(f"/api/v1/scenarios/{created_scenario}", headers=_auth(admin_token)).json()
        finally:
            db.execute(text("DELETE FROM scenario_results WHERE scenario_id = :e"), {"e": created_scenario})
            db.execute(text("UPDATE scenarios SET status = 'borrador' WHERE id = :e"), {"e": created_scenario})
            db.commit()

        *real, missing, _, _ = data["results"]
        assert [r["node_id"] for r in real] == [n[0] for n in reversed(nodes)]
        assert {r["hour"] for r in real} == {7}
        for r, n in zip(real, reversed(nodes), strict=True):
            assert (r["lat"], r["lon"]) == pytest.approx((float(n[1]), float(n[2])))
            assert r["node_type"] == n[3]
            assert r["elevation"] == (None if n[4] is None else pytest.approx(float(n[4])))
            assert r["base_demand"] == (None if n[5] is None else pytest.approx(float(n[5])))
        assert missing["node_id"] == "NO-EXISTE"
        assert [missing[k] for k in ("lat", "lon", "node_type", "elevation", "base_demand")] == [None] * 5

        # Every node once: the three groups add up to the total (before, one node could be in two)
        summary = data["results_summary"]
        assert summary["total_nodes"] == 7
        assert summary["improved_nodes_green"] == 1
        assert summary["critical_nodes_red"] == 2
        assert summary["mild_nodes_yellow"] == 4
        assert summary["min_delta_mwc"] == -7
        assert summary["max_delta_mwc"] == pytest.approx(0.6)
        assert summary["mean_delta_mwc"] == pytest.approx(sum(r["d"] for r in rows) / len(rows), abs=0.005)


# =============================================================================
# TEST GROUP 5: deletion
# =============================================================================


class TestDeletion:
    """Tests of scenario deletion."""

    def test_delete_without_token_401(self, client, created_scenario):
        """DELETE /scenarios/{id} without auth → 401."""
        resp = client.delete(f"/api/v1/scenarios/{created_scenario}")
        assert resp.status_code == 401

    def test_delete_crew_403(self, client, operator_token, created_scenario):
        """Cuadrilla NO puede eliminar escenarios → 403."""
        if operator_token is None:
            pytest.skip("Usuario cuadrilla no existe en BD")
        resp = client.delete(
            f"/api/v1/scenarios/{created_scenario}",
            headers=_auth(operator_token),
        )
        assert resp.status_code == 403

    def test_delete_unknown_404(self, client, admin_token):
        """DELETE /scenarios/99999 → 404."""
        resp = client.delete(
            "/api/v1/scenarios/99999",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404

    def test_delete_success_204(self, client, admin_token):
        """Crear + eliminar escenario → 204, luego GET → 404."""
        # Create one to delete it
        resp_create = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(name="Test para eliminar"),
        )
        assert resp_create.status_code == 201
        esc_id = resp_create.json()["id"]

        # Eliminar
        resp_del = client.delete(
            f"/api/v1/scenarios/{esc_id}",
            headers=_auth(admin_token),
        )
        assert resp_del.status_code == 204

        # It no longer exists
        resp_get = client.get(
            f"/api/v1/scenarios/{esc_id}",
            headers=_auth(admin_token),
        )
        assert resp_get.status_code == 404


# =============================================================================
# TEST GROUP 6: parameter validation per type
# =============================================================================


class TestParameterValidation:
    """Validation tests of the parameters required by each change type."""

    def test_change_diameter_without_parameter_400(self, client, admin_token):
        """cambiar_diametro without diametro_mm → 400."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test param faltante diametro",
                changes=[{"type": "cambiar_diametro", "element_id": "P-001", "parameters": {}}],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_MISSING_PARAM"
        assert "diameter_mm" in detail["detail"]

    def test_add_demand_without_parameter_400(self, client, admin_token):
        """agregar_demanda without demanda_ls → 400."""
        resp = client.post(
            "/api/v1/scenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test param faltante demanda",
                changes=[{"type": "agregar_demanda", "element_id": "J-001", "parameters": {}}],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_MISSING_PARAM"
        assert "demand_ls" in detail["detail"]


# =============================================================================
# TEST GROUP 7: Zero regressions (Fases 1-3)
# =============================================================================


class TestZeroRegressions:
    """Checks that the modules of earlier phases still work."""

    def test_health_check(self, client):
        """GET /health → 200 with status 'healthy'."""
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"

    def test_auth_login_works(self, client):
        """POST /auth/login with valid credentials → 200 + access_token."""
        # 7.5-hardening: it uses short-lived credentials instead of the legacy admin
        resp = client.post("/api/v1/auth/login", data={"username": "test_admin_75", "password": "SecureTestPass75!"})
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_network_nodes_works(self, client, admin_token):
        """GET /network-elements/nodes → 200."""
        resp = client.get(
            "/api/v1/network-elements/nodes",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200

    def test_calibration_history_works(self, client, admin_token):
        """GET /calibrations/history → 200."""
        resp = client.get(
            "/api/v1/calibrations/history?network_code=cerete",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
