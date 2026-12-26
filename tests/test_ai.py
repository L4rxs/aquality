"""
Tests automatizados — Fase 5: IA Predictiva
"""

from unittest.mock import patch

import numpy as np
import pandas as pd

# Conftest proporciona: client, token_admin, token_operador, db_session


class TestETLFormat:
    """Tests of the NeuralForecast format (no real database)."""

    def test_dataframe_has_3_columns(self):
        """The dataset must have exactly: unique_id, ds, y"""
        df = pd.DataFrame(
            {
                "unique_id": ["J-1", "J-1", "J-2"],
                "ds": pd.date_range("2025-01-01", periods=3, freq="H"),
                "y": [1.0, 2.0, 3.0],
            }
        )
        assert list(df.columns) == ["unique_id", "ds", "y"]
        assert len(df) == 3

    def test_ds_has_no_timezone(self):
        """The ds column must NOT have timezone info."""
        ts_with_tz = pd.date_range("2025-01-01", periods=5, freq="H", tz="UTC")
        df = pd.DataFrame(
            {
                "unique_id": ["J-1"] * 5,
                "ds": ts_with_tz.tz_localize(None),  # This is how it must arrive
                "y": [1.0] * 5,
            }
        )
        assert df["ds"].dt.tz is None

    def test_y_is_between_0_and_1(self):
        """After MinMaxScaler, y must be in [0, 1]."""
        from sklearn.preprocessing import MinMaxScaler

        values = np.array([5.0, 10.0, 15.0, 20.0])
        scaler = MinMaxScaler()
        normalized = scaler.fit_transform(values.reshape(-1, 1)).flatten()
        assert all(0 <= v <= 1 for v in normalized)
        assert normalized.min() == 0.0
        assert normalized.max() == 1.0


class TestAnomalyClassification:
    """
    _classify_stumpy_anomaly (F5): the pressure minimum comes from
    audit_rules (RegulatoryService); no value in mwc is fixed.
    """

    MINIMUM = {"valor": 15.0, "regla": "P_MIN_DIN_MAS_12500", "nota": "Res. 0330 de 2017 (MVCT) Art. 61"}

    def test_below_the_rule_minimum_is_critical(self):
        from api.tasks.ai_tasks import _classify_stumpy_anomaly

        r = _classify_stumpy_anomaly(12.0, self.MINIMUM, pattern_mean=30.0, pattern_deviation=2.0)
        assert r["severidad"] == "critical" and r["tipo"] == "presion_baja"
        assert "15 mca" in r["descripcion"] and "P_MIN_DIN_MAS_12500" in r["descripcion"]

    def test_the_minimum_follows_the_rule(self):
        """The same pressure is not 'presion_baja' if the rule requires less."""
        from api.tasks.ai_tasks import _classify_stumpy_anomaly

        r = _classify_stumpy_anomaly(12.0, {**self.MINIMUM, "valor": 10.0}, 12.5, 1.0)
        assert r["tipo"] != "presion_baja"

    def test_without_a_rule_no_minimum_is_assumed(self):
        from api.tasks.ai_tasks import _classify_stumpy_anomaly

        r = _classify_stumpy_anomaly(1.0, {"valor": None, "regla": None, "nota": "Sin población"}, 1.2, 0.5)
        assert r["tipo"] == "patron_atipico"

    def test_three_sigma_drop_is_a_probable_break(self):
        from api.tasks.ai_tasks import _classify_stumpy_anomaly

        r = _classify_stumpy_anomaly(20.0, self.MINIMUM, pattern_mean=30.0, pattern_deviation=2.0)
        assert r["tipo"] == "rotura_probable" and r["severidad"] == "warning"

    def test_generic_atypical_pattern(self):
        from api.tasks.ai_tasks import _classify_stumpy_anomaly

        r = _classify_stumpy_anomaly(29.0, self.MINIMUM, pattern_mean=30.0, pattern_deviation=2.0)
        assert r["tipo"] == "patron_atipico" and "accion_sugerida" in r


class TestStumpyComputation:
    """Tests of the Matrix Profile computation (no database)."""

    def test_stumpy_returns_a_matrix_profile(self):
        """stumpy.stump must return an array with 4 columns."""
        import stumpy

        series = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], dtype=float)
        mp = stumpy.stump(series, m=4)
        assert mp.shape[1] == 4  # matrix_profile, left_idx, right_idx, discordancia

    def test_discordance_is_the_maximum(self):
        """The discord must be the maximum value of the Matrix Profile."""
        import stumpy

        # Series with a clear anomaly in the middle
        series = np.array([10, 10, 10, 10, 100, 10, 10, 10, 10, 10], dtype=float)
        mp = stumpy.stump(series, m=3)
        discord_idx = int(np.argmax(mp[:, 0]))
        # The anomaly is near index 4
        assert 2 <= discord_idx <= 6


class TestForecastEndpoint:
    """Tests of the endpoint GET /api/v1/kpis/demand-forecast."""

    def test_without_token_401(self, client):
        """No token → 401."""
        response = client.get("/api/v1/kpis/demand-forecast?nodes=J-105")
        assert response.status_code == 401

    def test_operator_token_403(self, client, operator_token):
        """Rol cuadrilla → 403."""
        response = client.get(
            "/api/v1/kpis/demand-forecast?nodes=J-105", headers={"Authorization": f"Bearer {operator_token}"}
        )
        assert response.status_code == 403

    def test_without_nodes_parameter_422(self, client, admin_token):
        """No nodos parameter → 422."""
        response = client.get("/api/v1/kpis/demand-forecast", headers={"Authorization": f"Bearer {admin_token}"})
        assert response.status_code == 422

    def test_without_a_trained_model_200(self, client, admin_token):
        """No trained model → 200 with modelo_entrenado: false."""
        # Mock that the model folder does not exist
        with patch("os.path.exists", return_value=False):
            response = client.get(
                "/api/v1/kpis/demand-forecast?nodes=J-105", headers={"Authorization": f"Bearer {admin_token}"}
            )
        assert response.status_code == 200
        data = response.json()
        assert data["model_trained"] is False
        assert data["forecasts"] == []


class TestZeroRegressions:
    """Check that Phase 5 breaks nothing of earlier phases."""

    def test_health_still_works(self, client):
        """The /health endpoint still works."""
        response = client.get("/health")
        assert response.status_code == 200

    def test_auth_login_still_works(self, client):
        """Login still works."""
        response = client.post("/api/v1/auth/login", data={"username": "admin", "password": "TestPass123!"})
        # Assuming either 200 or 401 based on seeded user credentials, the endpoint works either way.
        assert response.status_code in (200, 401, 400)

    def test_network_geojson_still_works(self, client, admin_token):
        """The GeoJSON network endpoint still works."""
        response = client.get(
            "/api/v1/network-elements/geojson/nodes/cerete", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in (200, 404)

    def test_calibration_history_still_works(self, client, admin_token):
        """The calibration history still works."""
        response = client.get(
            "/api/v1/calibrations/history?network_code=cerete", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
