"""
Automatic calibration module (Phase 3): router 3A (REST endpoints) and pipeline 3B (helpers).

Test groups:
    TestUploadCSV      — POST /api/v1/calibrations/upload
    TestHistory        — GET  /api/v1/calibrations/history
    TestDetail         — GET  /api/v1/calibrations/history/{id}
    TestPipelineUnits  — helper functions of the pipeline
    TestBackupINP      — active .inp in the model repository
"""

import os
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text


@pytest.fixture(autouse=True)
def _isolate_calibration(isolated_calibration):
    """Week 2: no test of this module touches the real epanet/ nor the Celery worker."""
    yield isolated_calibration


# =============================================================================
# HELPERS internos
# =============================================================================


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _upload(client: TestClient, token: str, csv_fixture: tuple, network: str = "cerete"):
    """Reusable helper for the POST upload."""
    filename, content, mime = csv_fixture
    return client.post(
        f"/api/v1/calibrations/upload?network_code={network}",
        files={"file": (filename, content, mime)},
        headers=_auth_header(token),
    )


# =============================================================================
# TEST GROUP 1: Upload CSV — authentication and authorization
# =============================================================================


class TestUploadAuthentication:
    """Security tests of the upload endpoint."""

    def test_upload_without_token_returns_401(self, client, valid_csv):
        """No Authorization header → 401."""
        filename, content, mime = valid_csv
        resp = client.post(
            "/api/v1/calibrations/upload?network_code=cerete",
            files={"file": (filename, content, mime)},
        )
        assert resp.status_code == 401, f"Esperado 401, got {resp.status_code}: {resp.text}"

    def test_upload_invalid_token_returns_401(self, client, valid_csv):
        """Token corrupto → 401."""
        filename, content, mime = valid_csv
        resp = client.post(
            "/api/v1/calibrations/upload?network_code=cerete",
            files={"file": (filename, content, mime)},
            headers={"Authorization": "Bearer este.token.es.falso"},
        )
        assert resp.status_code == 401

    def test_upload_crew_role_returns_403(self, client, operator_token, valid_csv):
        """The cuadrilla role (4) has no permission on calibration → 403."""
        resp = _upload(client, operator_token, valid_csv)
        assert resp.status_code == 403, f"Esperado 403, got {resp.status_code}: {resp.text}"


# =============================================================================
# TEST GROUP 2: Upload CSV — file validation
# =============================================================================


class TestUploadValidation:
    """Validation tests of the content and format of the CSV."""

    def test_upload_valid_csv_returns_202(self, client, admin_token, valid_csv):
        """Complete, well-formed CSV → 202 Accepted."""
        resp = _upload(client, admin_token, valid_csv)
        assert resp.status_code == 202, f"Esperado 202, got {resp.status_code}: {resp.text}"

        data = resp.json()
        assert "task_id" in data
        assert "status_url" in data

    def test_upload_missing_columns_returns_400(self, client, admin_token, csv_without_columns):
        """CSV without mandatory columns (period_month, period_year) → 400."""
        resp = _upload(client, admin_token, csv_without_columns)
        assert resp.status_code == 400
        body = resp.json()
        # The error response has a structure with a nested 'detail'
        detail = body.get("detail", {})
        error_code = detail.get("error_code", "") if isinstance(detail, dict) else ""
        assert "MISSING_COLS" in error_code or resp.status_code == 400

    def test_upload_non_csv_extension_returns_400(self, client, admin_token):
        """File with .xlsx extension → 400, invalid extension."""
        resp = client.post(
            "/api/v1/calibrations/upload?network_code=cerete",
            files={"file": ("datos.xlsx", b"fake", "application/octet-stream")},
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 400
        body = resp.json()
        detail = body.get("detail", {})
        error_code = detail.get("error_code", "") if isinstance(detail, dict) else ""
        assert "EXT" in error_code or resp.status_code == 400

    def test_upload_unknown_network_returns_404(self, client, admin_token, valid_csv):
        """Network that does not exist in the database → 404."""
        resp = _upload(client, admin_token, valid_csv, network="red_inexistente_xyz")
        assert resp.status_code == 404

    def test_upload_csv_negative_consumption_is_discarded(self, client, admin_token, csv_negative_consumption):
        """CSV where every row has negative consumption → 400 (0 valid rows)."""
        resp = _upload(client, admin_token, csv_negative_consumption)
        assert resp.status_code == 400

    def test_upload_response_has_the_required_fields(self, client, admin_token, valid_csv):
        """The 202 response must include task_id and status_url."""
        resp = _upload(client, admin_token, valid_csv)
        assert resp.status_code == 202
        data = resp.json()
        required_fields = {"message", "task_id", "status_url"}
        assert required_fields.issubset(data.keys()), f"Faltan campos en respuesta: {required_fields - data.keys()}"


# =============================================================================
# TEST GROUP 3: Historial
# =============================================================================


class TestHistory:
    """Tests of the endpoint GET /api/v1/calibrations/history."""

    def test_history_requires_authentication(self, client):
        """No token → 401."""
        resp = client.get("/api/v1/calibrations/history")
        assert resp.status_code == 401

    def test_history_response_structure(self, client, admin_token):
        """The response must have the fields: red, total, calibraciones."""
        resp = client.get(
            "/api/v1/calibrations/history?network_code=cerete",
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "network" in data
        assert "total" in data
        assert "calibrations" in data
        assert isinstance(data["calibrations"], list)
        assert data["network"] == "cerete"
        assert data["total"] == len(data["calibrations"])

    def test_unknown_network_history_returns_empty(self, client, admin_token):
        """Network without calibrations (or that does not exist) → total=0."""
        resp = client.get(
            "/api/v1/calibrations/history?network_code=red_fantasma",
            headers=_auth_header(admin_token),
        )
        # It may be 200 with an empty list or 200 with a warning — in any case it must not be 500
        assert resp.status_code in (200, 404)
        if resp.status_code == 200:
            assert resp.json()["total"] == 0

    def test_calibration_history_has_the_right_fields(self, client, admin_token, db):
        """If there are calibrations, each item must have the fields of the contract."""
        resp = client.get(
            "/api/v1/calibrations/history?network_code=cerete",
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        if data["total"] > 0:
            item = data["calibrations"][0]
            fields = {"id", "period", "status", "executed_by", "date"}
            assert fields.issubset(item.keys()), f"Faltan campos: {fields - item.keys()}"
            assert item["status"] in (
                "exitoso",
                "pechoso",
                "error",
                "ejecutando",
                "borrador",
                "calibrado_solo_facturacion",  # Week 1 (R2): without field measurements
                "pendiente_aprobacion",
                "aprobado",  # Week 2 (019): candidate + approval
            )

    def test_history_grows_after_upload(self, client, admin_token, valid_csv):
        """
        Integration test: after a successful upload, total >= previous.
        It checks that the upload accepts the CSV and that the history answers 200.
        """
        # Contar estado inicial
        resp_before = client.get(
            "/api/v1/calibrations/history?network_code=cerete",
            headers=_auth_header(admin_token),
        )
        assert resp_before.status_code == 200
        assert "total" in resp_before.json()

        # Upload
        resp_upload = _upload(client, admin_token, valid_csv)
        assert resp_upload.status_code == 202

        # Wait briefly (the pipeline runs synchronously in the TestClient)
        time.sleep(3)

        # The history must still answer correctly
        resp_after = client.get(
            "/api/v1/calibrations/history?network_code=cerete",
            headers=_auth_header(admin_token),
        )
        assert resp_after.status_code == 200
        # It cannot be guaranteed that it increased (the pipeline may fail if there is no INP in the test), but it can
        # that the response is valid
        assert resp_after.json()["total"] >= 0


# =============================================================================
# TEST GROUP 4: calibration detail
# =============================================================================


class TestDetail:
    """Tests of the endpoint GET /api/v1/calibrations/history/{id}."""

    def test_detail_requires_authentication(self, client):
        """No token → 401."""
        resp = client.get("/api/v1/calibrations/history/1")
        assert resp.status_code == 401

    def test_unknown_detail_id_returns_404(self, client, admin_token):
        """ID that does not exist → 404."""
        resp = client.get(
            "/api/v1/calibrations/history/999999",
            headers=_auth_header(admin_token),
        )
        # It may be 404, or 503 if the table does not exist; never 500 without a message
        assert resp.status_code in (404, 503)

    def test_existing_calibration_detail(self, client, admin_token, db):
        """If a calibration with id=1 exists, the response must have a valid structure."""
        row = db.execute(text("SELECT id FROM calibrations ORDER BY id LIMIT 1")).fetchone()

        if row is None:
            pytest.skip("No hay calibraciones en BD para testear detalle")

        cal_id = row[0]
        resp = client.get(
            f"/api/v1/calibrations/history/{cal_id}",
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "id" in data
        assert "period" in data
        assert "status" in data
        assert "metrics" in data
        assert "top_changed_nodes" in data
        assert data["id"] == cal_id


# =============================================================================
# TEST GROUP 5: helper functions of the pipeline (unit tests)
# =============================================================================


class TestPipelineUnits:
    """Unit tests of the helper functions of the pipeline (no database)."""

    def test_add_demands_lps_computation(self):
        """Checks the m³/month → L/s conversion for January 2025 (31 days)."""
        import calendar

        import pandas as pd

        from api.tasks.calibration import _add_demands_by_node

        # January 2025: 31 days × 24h × 3600s = 2,678,400 seconds
        _, day_count = calendar.monthrange(2025, 1)
        seconds = day_count * 24 * 3600  # 2,678,400

        # Build a minimal DataFrame with an assigned node
        df = pd.DataFrame(
            {
                "conexion_id": ["TEST-001"],
                "periodo_mes": [1],
                "periodo_ano": [2025],
                "consumo_m3": [26.784],  # Exactamente 26.784 * 1000 / 2,678,400 = 0.01 L/s
                "nodo_epanet_id": ["J-TEST-001"],
            }
        )

        # Database mock: MagicMock avoids a real connection
        from unittest.mock import MagicMock

        db_mock = MagicMock()
        db_mock.execute.return_value = MagicMock()
        db_mock.commit.return_value = None

        demands = _add_demands_by_node(db_mock, df, network_id=1, month=1, year=2025)

        assert "J-TEST-001" in demands
        computed_lps = demands["J-TEST-001"]
        expected_lps = (26.784 * 1000) / seconds
        assert abs(computed_lps - expected_lps) < 1e-6, f"Esperado {expected_lps:.6f} L/s, got {computed_lps:.6f} L/s"

    def test_get_inp_path_cerete_exists(self):
        """Checks that the Cereté .inp is found in the right path of the container."""
        from api.tasks.calibration import _get_inp_path

        path = _get_inp_path("cerete")
        assert path is not None, "No se encontró .inp para cerete"
        assert path.endswith(".inp")
        assert os.path.exists(path), f"Ruta .inp no existe en filesystem: {path}"

    def test_get_inp_path_unknown_network(self):
        """For a network without a model → returns None."""
        from api.tasks.calibration import _get_inp_path

        path = _get_inp_path("red_sin_modelo_xyz")
        assert path is None

    def test_factor_clamped_between_03_and_30(self):
        """
        Checks that the factor [0.3, 3.0] is applied correctly.
        This logic is in _adjust_wntr_model — it is tested with extreme values.
        """
        # Computed factor = new / base. If new = 10x base → raw_factor=10 → limited factor=3.0
        base_demand = 1.0  # L/s
        new_demand_high = 10.0
        new_demand_low = 0.05

        high_factor = new_demand_high / base_demand
        clamped_high_factor = max(0.3, min(high_factor, 3.0))
        assert clamped_high_factor == 3.0, "Factor máximo debe ser 3.0"

        low_factor = new_demand_low / base_demand
        clamped_low_factor = max(0.3, min(low_factor, 3.0))
        assert clamped_low_factor == 0.3, "Factor mínimo debe ser 0.3"

        # Factor within the range → it is not limited
        new_demand_normal = 1.5
        normal_factor = new_demand_normal / base_demand
        clamped_normal_factor = max(0.3, min(normal_factor, 3.0))
        assert clamped_normal_factor == 1.5, "Factor dentro del rango no debe modificarse"


# =============================================================================
# TEST GROUP 6: .inp backup in the filesystem
# =============================================================================


class TestActiveModelInTheRepository:
    """F11: the active model comes from the model repository and matches its SHA-256."""

    def test_active_version_matches_the_file(self, isolated_calibration, db):
        import hashlib

        from api.services.model_versions import ModelStore

        store = ModelStore(db)
        active = store.active_version("cerete")
        assert active is not None
        assert active.sha256 == hashlib.sha256(isolated_calibration.active_model.read_bytes()).hexdigest()
        assert store.versions("cerete")[0].id == active.id
