"""
Phase 7: IoT/SCADA telemetry.

Coverage:
  - POST /api/v1/telemetry/ingestion (auth, batch, fuera_rango, empty array)
  - GET /api/v1/telemetry/fusion/{node_id} (auth, response structure)
  - ReadingSchema (physical range validator, invalid sensor_type)
  - Celery tasks (import and structure)
  - No regressions of Phases 1-6 (health, auth, network, calibration, balance, quality, KPIs)

Run:
  docker compose exec -e PYTHONPATH=/app/src api python -m pytest tests/test_phase7.py -v --tb=short
"""

from datetime import UTC, datetime

import pytest

# =============================================================================
# FIXTURES (reusable, compatible with conftest.py)
# =============================================================================


@pytest.fixture(scope="module")
def test_client():
    """TestClient of the module (works locally and in Docker)."""
    from fastapi.testclient import TestClient

    from api.main import app

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(scope="session")
def token_admin(client):
    """Local fixture updated to the 7.5 short-lived credentials"""
    from sqlalchemy import text

    from api.core.database import SessionLocal
    from api.core.security import hash_password

    test_user = "test_admin_75"
    test_pass = "SecureTestPass75!"

    with SessionLocal() as db:
        role_row = db.execute(text("SELECT id FROM roles WHERE name='admin' LIMIT 1")).fetchone()
        role_id = role_row[0] if role_row else 1
        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:role_id, :user, :email, :name, :pwd, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password, is_active = TRUE
        """),
            {
                "role_id": role_id,
                "user": test_user,
                "email": "test@admin.local",
                "name": "Test Admin 7.5",
                "pwd": hash_password(test_pass),
            },
        )
        db.commit()

    resp = client.post("/api/v1/auth/login", data={"username": test_user, "password": test_pass})
    assert resp.status_code == 200, f"Login admin falló: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def auth(token_admin):
    """Authorization headers for admin."""
    return {"Authorization": f"Bearer {token_admin}"}


# =============================================================================
# TESTS FASE 7A: INGESTA
# =============================================================================


class TestTelemetryIngestion:
    """Tests of the endpoint POST /api/v1/telemetry/ingestion."""

    def test_ingestion_401_without_token(self, test_client):
        """No token → 401 Unauthorized."""
        res = test_client.post("/api/v1/telemetry/ingestion", json=[])
        assert res.status_code == 401

    def test_ingestion_400_empty_array(self, test_client, auth):
        """Empty array → 400 Bad Request."""
        res = test_client.post("/api/v1/telemetry/ingestion", json=[], headers=auth)
        assert res.status_code == 400

    def test_ingestion_200_valid_reading(self, test_client, auth):
        """Normal reading within range → 200, recibidos=1.

        Week 1 (R3): the nodes must exist in the twin; real nodes of Cereté (red_id=1) are used
        instead of fictitious IDs.
        """
        body = [
            {
                "network_id": 1,
                "node_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T00:00:00Z",
                "sensor_type": "presion",
                "value": 25.5,
            }
        ]
        res = test_client.post("/api/v1/telemetry/ingestion", json=body, headers=auth)
        assert res.status_code == 200
        data = res.json()
        assert data["received"] == 1
        assert "errors" in data
        assert "timestamp" in data

    def test_ingestion_200_multiple_batch(self, test_client, auth):
        """Batch of 3 readings → recibidos=3."""
        body = [
            {
                "network_id": 1,
                "node_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T01:00:00Z",
                "sensor_type": "presion",
                "value": 30.0,
            },
            {
                "network_id": 1,
                "node_id": "BQ_BELLA_VISTA",
                "timestamp": "2026-01-01T01:00:00Z",
                "sensor_type": "caudal",
                "value": 10.5,
            },
            {
                "network_id": 1,
                "node_id": "BQ_EL_PROGRESO_1",
                "timestamp": "2026-01-01T01:00:00Z",
                "sensor_type": "cloro",
                "value": 1.2,
            },
        ]
        res = test_client.post("/api/v1/telemetry/ingestion", json=body, headers=auth)
        assert res.status_code == 200
        assert res.json()["received"] == 3

    def test_ingestion_200_out_of_range_does_not_reject(self, test_client, auth):
        """
        Out-of-range value (pressure 999 mwc) → 200.
        It NEVER rejects the batch; it sets data_quality='fuera_rango' and stores it.
        """
        body = [
            {
                "network_id": 1,
                "node_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T02:00:00Z",
                "sensor_type": "presion",
                "value": 999.0,
            }
        ]
        res = test_client.post("/api/v1/telemetry/ingestion", json=body, headers=auth)
        assert res.status_code == 200
        assert res.json()["received"] == 1

    def test_ingestion_422_invalid_sensor_type(self, test_client, auth):
        """Invalid sensor_type → 422 Validation Error."""
        body = [
            {
                "network_id": 1,
                "node_id": "BQ_20_DE_JULIO",
                "timestamp": "2026-01-01T03:00:00Z",
                "sensor_type": "temperatura",
                "value": 20.0,
            }
        ]
        res = test_client.post("/api/v1/telemetry/ingestion", json=body, headers=auth)
        assert res.status_code == 422


# =============================================================================
# PHASE 7A TESTS: SCHEMA VALIDATION (unit tests without a database)
# =============================================================================


class TestReadingSchema:
    """Unit tests of the Pydantic schema ReadingSchema."""

    def test_valid_reading(self):
        """Reading with every field right."""
        from api.routers.telemetry import ReadingSchema

        reading = ReadingSchema(
            network_id=1,
            node_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            sensor_type="presion",
            value=25.0,
        )
        assert reading.data_quality == "valido"
        assert reading.value == 25.0

    def test_out_of_range_reading_flags_quality(self):
        """Pressure > 120 → data_quality changes to 'fuera_rango'."""
        from api.routers.telemetry import ReadingSchema

        reading = ReadingSchema(
            network_id=1,
            node_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            sensor_type="presion",
            value=150.0,
        )
        assert reading.data_quality == "fuera_rango"

    def test_valid_chlorine_reading(self):
        """Chlorine 2.5 mg/L (within 0-5) → quality 'valido'."""
        from api.routers.telemetry import ReadingSchema

        reading = ReadingSchema(
            network_id=1,
            node_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            sensor_type="cloro",
            value=2.5,
        )
        assert reading.data_quality == "valido"

    def test_chlorine_reading_out_of_range(self):
        """Chlorine 7.0 mg/L (outside 0-5) → 'fuera_rango'."""
        from api.routers.telemetry import ReadingSchema

        reading = ReadingSchema(
            network_id=1,
            node_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            sensor_type="cloro",
            value=7.0,
        )
        assert reading.data_quality == "fuera_rango"

    def test_negative_flow_reading_out_of_range(self):
        """Caudal negativo → 'fuera_rango'."""
        from api.routers.telemetry import ReadingSchema

        reading = ReadingSchema(
            network_id=1,
            node_id="J-1",
            timestamp=datetime(2026, 1, 1, tzinfo=UTC),
            sensor_type="caudal",
            value=-5.0,
        )
        assert reading.data_quality == "fuera_rango"

    def test_invalid_sensor_type_raises(self):
        """tipo_sensor no reconocido → ValidationError."""
        from pydantic import ValidationError

        from api.routers.telemetry import ReadingSchema

        with pytest.raises(ValidationError):
            ReadingSchema(
                network_id=1,
                node_id="J-1",
                timestamp=datetime(2026, 1, 1, tzinfo=UTC),
                sensor_type="ph",
                value=7.0,
            )


# =============================================================================
# TESTS FASE 7B: FUSION ENDPOINT
# =============================================================================


class TestFusionEndpoint:
    """Tests of the endpoint GET /api/v1/telemetry/fusion/{node_id}."""

    def test_fusion_401_without_token(self, test_client):
        """No token → 401."""
        res = test_client.get("/api/v1/telemetry/fusion/J-1?network_id=1")
        assert res.status_code == 401

    def test_fusion_200_structure(self, test_client, auth):
        """With a valid token → 200 with the field 'data'."""
        res = test_client.get("/api/v1/telemetry/fusion/J-1?network_id=1", headers=auth)
        assert res.status_code == 200
        data = res.json()
        assert "data" in data
        assert isinstance(data["data"], list)

    def test_fusion_422_without_network_id(self, test_client, auth):
        """Without the query param network_id → 422."""
        res = test_client.get("/api/v1/telemetry/fusion/J-1", headers=auth)
        assert res.status_code == 422


# =============================================================================
# PHASE 7B TESTS: CELERY TASKS (import and structure)
# =============================================================================


class TestCeleryTasks:
    """Checks that the Celery tasks are imported correctly."""

    def test_import_aggregate_fuse(self):
        """The aggregation/fusion task can be imported."""
        from api.tasks.telemetry_tasks import aggregate_fuse_telemetry

        assert callable(aggregate_fuse_telemetry)

    def test_import_clean_raw(self):
        """The cleanup task can be imported."""
        from api.tasks.telemetry_tasks import clean_raw_telemetry

        assert callable(clean_raw_telemetry)

    def test_task_has_the_default_queue(self):
        """The tasks go to the 'default' queue, not to the simulation ones (F3: according to task_routes)."""
        from core.celery_app import celery_app

        for name in (
            "api.tasks.telemetry_tasks.aggregate_fuse_telemetry",
            "api.tasks.telemetry_tasks.clean_raw_telemetry",
        ):
            assert celery_app.amqp.router.route({}, name)["queue"].name == "default", name


# =============================================================================
# ZERO REGRESSIONS: FASES 1-6
# =============================================================================


class TestZeroRegressions:
    """
    Checks that Phase 7 does NOT break any existing feature.
    Each test validates a key endpoint of earlier phases.
    """

    def test_zr_health(self, test_client):
        """[F0] /health sigue respondiendo."""
        res = test_client.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "healthy"

    def test_zr_auth_login(self, test_client):
        """[F2] Login sigue funcionando."""
        login_data = {"username": "test_admin_75", "password": "SecureTestPass75!"}
        res = test_client.post("/api/v1/auth/login", data=login_data)
        assert res.status_code == 200, f"Login falló: {res.text}"
        assert "access_token" in res.json()

    def test_zr_network_nodes(self, test_client, auth):
        """[F2] The GeoJSON network endpoint still answers."""
        res = test_client.get("/api/v1/network-elements/nodes", headers=auth)
        assert res.status_code == 200

    def test_zr_calibration_history(self, test_client, auth):
        """[F3] The calibration history still answers."""
        res = test_client.get("/api/v1/calibrations/history?network_code=cerete", headers=auth)
        assert res.status_code == 200

    def test_zr_kpis_forecast(self, test_client, auth):
        """[F5] The AI prediction endpoint still answers."""
        res = test_client.get("/api/v1/kpis/demand-forecast?nodes=J-1", headers=auth)
        # 200 if there is a model, 404 if the model/node does not exist
        assert res.status_code in (200, 404)

    def test_zr_balance_nrw(self, test_client, auth):
        """[F6A] The water balance still answers."""
        res = test_client.get("/api/v1/water-balance/nrw", headers=auth)
        assert res.status_code == 200

    def test_zr_quality_chlorine(self, test_client, auth):
        """[F6B] Water quality still answers."""
        res = test_client.get("/api/v1/quality/chlorine?network_code=cerete", headers=auth)
        assert res.status_code == 200

    def test_zr_reports_history(self, test_client, auth):
        """[F6C] Reportes sigue respondiendo."""
        res = test_client.get("/api/v1/reports/history", headers=auth)
        assert res.status_code == 200
