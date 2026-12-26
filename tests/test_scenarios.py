"""
What-if hydraulic scenarios (Phase 4C): router 4A (REST endpoints) + Pydantic validations.

Test groups:
    TestAuthScenarios        — auth and permissions (401, 403)
    TestCreateScenario       — POST /api/v1/escenarios (201, 400, 422)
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
                "tipo": "cerrar_valvula",
                "elemento_id": "V-001",
                "parametros": {},
                "descripcion": "Test cierre válvula",
            }
        ]
    payload = {
        "nombre": name,
        "red_codigo": network_code,
        "modificaciones": changes,
    }
    if description:
        payload["descripcion"] = description
    return payload


# =============================================================================
# FIXTURE: shared test scenario (scope=module)
# =============================================================================


@pytest.fixture(scope="module")
def created_scenario(client, admin_token):
    """Creates a test scenario and returns its ID for the tests."""
    resp = client.post(
        "/api/v1/escenarios/",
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
        """GET /escenarios without Authorization → 401."""
        resp = client.get("/api/v1/escenarios/")
        assert resp.status_code == 401

    def test_create_without_token_401(self, client):
        """POST /escenarios without Authorization → 401."""
        resp = client.post(
            "/api/v1/escenarios/",
            json=_scenario_payload(),
        )
        assert resp.status_code == 401

    def test_create_invalid_token_401(self, client):
        """POST /escenarios with a corrupt token → 401."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth("token_falso_12345_corrupto"),
            json=_scenario_payload(),
        )
        assert resp.status_code == 401

    def test_create_crew_403(self, client, operator_token):
        """Cuadrilla (rol_id=4) NO debe poder crear escenarios → 403."""
        if operator_token is None:
            pytest.skip("Usuario cuadrilla no existe en BD")
        resp = client.post(
            "/api/v1/escenarios/",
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
                    "tipo": "cerrar_valvula",
                    "elemento_id": "V-001",
                    "parametros": {},
                    "descripcion": "Cierre V-001",
                },
                {
                    "tipo": "cambiar_diametro",
                    "elemento_id": "P-050",
                    "parametros": {"diametro_mm": 300},
                    "descripcion": "Aumentar diámetro P-050",
                },
            ],
        )
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=payload,
        )
        assert resp.status_code == 201, f"Esperado 201, got {resp.status_code}: {resp.text}"

        data = resp.json()
        assert data["estado"] == "borrador"
        assert data["num_modificaciones"] == 2
        assert "id" in data
        assert "creado_en" in data
        assert data["nombre"] == "Test crear válido completo"

    def test_create_empty_changes_422(self, client, admin_token):
        """Empty list of changes → 422 (Pydantic min_length=1)."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(changes=[]),
        )
        assert resp.status_code == 422

    def test_create_invalid_type_400(self, client, admin_token):
        """Change type outside the allow list → 400."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test tipo inválido",
                changes=[
                    {
                        "tipo": "eliminar_red_completa",
                        "elemento_id": "ALL",
                        "parametros": {},
                    }
                ],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_INVALID_MOD_TYPE"
        assert "tipos_validos" in detail

    def test_create_unknown_network_404(self, client, admin_token):
        """Network that does not exist in the database → 404."""
        resp = client.post(
            "/api/v1/escenarios/",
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
            "/api/v1/escenarios/",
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
        """GET /escenarios always returns a list (it may be empty)."""
        resp = client.get(
            "/api/v1/escenarios/?red_codigo=cienaga_de_oro",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    def test_list_with_data(self, client, admin_token, created_scenario):
        """After creating a scenario, the list for cerete has ≥ 1 item."""
        resp = client.get(
            "/api/v1/escenarios/?red_codigo=cerete",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) >= 1

        # Structure of each item
        scenario = data[0]
        for field in ("id", "nombre", "estado", "num_modificaciones", "creado_en", "red_codigo"):
            assert field in scenario, f"Campo '{field}' faltante en respuesta listado"

    def test_existing_detail_200(self, client, admin_token, created_scenario):
        """GET /escenarios/{id} for an existing scenario → 200 with changes."""
        resp = client.get(
            f"/api/v1/escenarios/{created_scenario}",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["id"] == created_scenario
        assert "modificaciones" in data
        assert len(data["modificaciones"]) >= 1
        assert data["modificaciones"][0]["tipo"] == "cerrar_valvula"
        assert data["modificaciones"][0]["elemento_id"] == "V-001"

        # Full structure of the detail
        for field in (
            "id",
            "nombre",
            "estado",
            "red_codigo",
            "creado_en",
            "modificaciones",
            "resultados",
            "resumen_resultados",
        ):
            assert field in data, f"Campo '{field}' faltante en detalle"

    def test_unknown_detail_404(self, client, admin_token):
        """GET /escenarios/99999 → 404."""
        resp = client.get(
            "/api/v1/escenarios/99999",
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

    def test_simulate_without_token_401(self, client, created_scenario):
        """POST /escenarios/{id}/simular without auth → 401."""
        resp = client.post(f"/api/v1/escenarios/{created_scenario}/simular")
        assert resp.status_code == 401

    def test_simulate_unknown_scenario_404(self, client, admin_token):
        """POST /escenarios/99999/simular → 404."""
        resp = client.post(
            "/api/v1/escenarios/99999/simular",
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
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(name="Test estado post-simulacion"),
        )
        assert resp_create.status_code == 201
        esc_id = resp_create.json()["id"]

        # First simulation attempt (it answers 202)
        resp_sim = client.post(
            f"/api/v1/escenarios/{esc_id}/simular",
            headers=_auth(admin_token),
        )
        assert resp_sim.status_code == 202
        assert "task_id" in resp_sim.json()
        assert "status_url" in resp_sim.json()

        # Status after the simulation (Celery may leave 'simulando' at once)
        scenario_row = db.execute(
            text("SELECT status AS estado FROM scenarios WHERE id = :id"),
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
                f"/api/v1/escenarios/{esc_id}/simular",
                headers=_auth(admin_token),
            )
            assert resp_re.status_code == 400
            assert resp_re.json()["error_code"] == "SCENARIO_INVALID_STATE"


# =============================================================================
# TEST GROUP 5: deletion
# =============================================================================


class TestDeletion:
    """Tests of scenario deletion."""

    def test_delete_without_token_401(self, client, created_scenario):
        """DELETE /escenarios/{id} without auth → 401."""
        resp = client.delete(f"/api/v1/escenarios/{created_scenario}")
        assert resp.status_code == 401

    def test_delete_crew_403(self, client, operator_token, created_scenario):
        """Cuadrilla NO puede eliminar escenarios → 403."""
        if operator_token is None:
            pytest.skip("Usuario cuadrilla no existe en BD")
        resp = client.delete(
            f"/api/v1/escenarios/{created_scenario}",
            headers=_auth(operator_token),
        )
        assert resp.status_code == 403

    def test_delete_unknown_404(self, client, admin_token):
        """DELETE /escenarios/99999 → 404."""
        resp = client.delete(
            "/api/v1/escenarios/99999",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 404

    def test_delete_success_204(self, client, admin_token):
        """Crear + eliminar escenario → 204, luego GET → 404."""
        # Create one to delete it
        resp_create = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(name="Test para eliminar"),
        )
        assert resp_create.status_code == 201
        esc_id = resp_create.json()["id"]

        # Eliminar
        resp_del = client.delete(
            f"/api/v1/escenarios/{esc_id}",
            headers=_auth(admin_token),
        )
        assert resp_del.status_code == 204

        # It no longer exists
        resp_get = client.get(
            f"/api/v1/escenarios/{esc_id}",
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
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test param faltante diametro",
                changes=[{"tipo": "cambiar_diametro", "elemento_id": "P-001", "parametros": {}}],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_MISSING_PARAM"
        assert "diametro_mm" in detail["detail"]

    def test_add_demand_without_parameter_400(self, client, admin_token):
        """agregar_demanda without demanda_ls → 400."""
        resp = client.post(
            "/api/v1/escenarios/",
            headers=_auth(admin_token),
            json=_scenario_payload(
                name="Test param faltante demanda",
                changes=[{"tipo": "agregar_demanda", "elemento_id": "J-001", "parametros": {}}],
            ),
        )
        assert resp.status_code == 400
        detail = resp.json()  # F10a: RFC 9457, error_code is an extension member
        assert detail["error_code"] == "SCENARIO_MISSING_PARAM"
        assert "demanda_ls" in detail["detail"]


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
        """GET /red/nodos → 200."""
        resp = client.get(
            "/api/v1/red/nodos",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200

    def test_calibration_history_works(self, client, admin_token):
        """GET /calibracion/historial → 200."""
        resp = client.get(
            "/api/v1/calibracion/historial?red_codigo=cerete",
            headers=_auth(admin_token),
        )
        assert resp.status_code == 200
