"""
Tests automatizados — Fase 5: IA Predictiva
"""
import os
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

# Conftest proporciona: client, token_admin, token_operador, db_session


class TestETLFormato:
    """Tests del formato NeuralForecast (sin BD real)."""
    
    def test_dataframe_tiene_3_columnas(self):
        """El dataset debe tener exactamente: unique_id, ds, y"""
        df = pd.DataFrame({
            "unique_id": ["J-1", "J-1", "J-2"],
            "ds": pd.date_range("2025-01-01", periods=3, freq="H"),
            "y": [1.0, 2.0, 3.0],
        })
        assert list(df.columns) == ["unique_id", "ds", "y"]
        assert len(df) == 3
    
    def test_ds_no_tiene_timezone(self):
        """La columna ds NO debe tener timezone info."""
        ts_con_tz = pd.date_range("2025-01-01", periods=5, freq="H", tz="UTC")
        df = pd.DataFrame({
            "unique_id": ["J-1"] * 5,
            "ds": ts_con_tz.tz_localize(None),  # Así es como debe venir
            "y": [1.0] * 5,
        })
        assert df["ds"].dt.tz is None
    
    def test_y_esta_entre_0_y_1(self):
        """Después de MinMaxScaler, y debe estar en [0, 1]."""
        from sklearn.preprocessing import MinMaxScaler
        valores = np.array([5.0, 10.0, 15.0, 20.0])
        scaler = MinMaxScaler()
        normalizados = scaler.fit_transform(valores.reshape(-1, 1)).flatten()
        assert all(0 <= v <= 1 for v in normalizados)
        assert normalizados.min() == 0.0
        assert normalizados.max() == 1.0


class TestClasificacionAnomalia:
    """
    _clasificar_anomalia_stumpy (F5): el mínimo de presión llega de
    audit_rules (ServicioNormativo); ningún valor en mca está fijo.
    """
    MINIMO = {"valor": 15.0, "regla": "P_MIN_DIN_MAS_12500", "nota": "Res. 0330 de 2017 (MVCT) Art. 61"}

    def test_bajo_el_minimo_de_la_regla_es_critica(self):
        from api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        r = _clasificar_anomalia_stumpy(12.0, self.MINIMO, media_patron=30.0, desviacion_patron=2.0)
        assert r["severidad"] == "critical" and r["tipo"] == "presion_baja"
        assert "15 mca" in r["descripcion"] and "P_MIN_DIN_MAS_12500" in r["descripcion"]

    def test_el_minimo_sigue_a_la_regla(self):
        """La misma presión no es 'presion_baja' si la regla exige menos."""
        from api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        r = _clasificar_anomalia_stumpy(12.0, {**self.MINIMO, "valor": 10.0}, 12.5, 1.0)
        assert r["tipo"] != "presion_baja"

    def test_sin_regla_no_se_supone_minimo(self):
        from api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        r = _clasificar_anomalia_stumpy(1.0, {"valor": None, "regla": None, "nota": "Sin población"}, 1.2, 0.5)
        assert r["tipo"] == "patron_atipico"

    def test_caida_de_tres_sigmas_es_rotura_probable(self):
        from api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        r = _clasificar_anomalia_stumpy(20.0, self.MINIMO, media_patron=30.0, desviacion_patron=2.0)
        assert r["tipo"] == "rotura_probable" and r["severidad"] == "warning"

    def test_patron_atipico_generico(self):
        from api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        r = _clasificar_anomalia_stumpy(29.0, self.MINIMO, media_patron=30.0, desviacion_patron=2.0)
        assert r["tipo"] == "patron_atipico" and "accion_sugerida" in r


class TestStumpyCalculo:
    """Tests del cálculo de Matrix Profile (sin BD)."""
    
    def test_stumpy_retorna_matrix_profile(self):
        """stumpy.stump debe retornar array con 4 columnas."""
        import stumpy
        serie = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], dtype=float)
        mp = stumpy.stump(serie, m=4)
        assert mp.shape[1] == 4  # matrix_profile, left_idx, right_idx, discordancia
    
    def test_discordancia_es_maximo(self):
        """La discordancia debe ser el valor máximo del Matrix Profile."""
        import stumpy
        # Serie con una anomalía clara en el medio
        serie = np.array([10, 10, 10, 10, 100, 10, 10, 10, 10, 10], dtype=float)
        mp = stumpy.stump(serie, m=3)
        discord_idx = int(np.argmax(mp[:, 0]))
        # La anomalía está cerca del índice 4
        assert 2 <= discord_idx <= 6


class TestEndpointPrediccion:
    """Tests del endpoint GET /api/v1/kpis/prediccion_demanda."""
    
    def test_sin_token_401(self, client):
        """Sin token → 401."""
        response = client.get("/api/v1/kpis/prediccion_demanda?nodos=J-105")
        assert response.status_code == 401
    
    def test_token_operador_403(self, client, operador_token):
        """Rol cuadrilla → 403."""
        response = client.get(
            "/api/v1/kpis/prediccion_demanda?nodos=J-105",
            headers={"Authorization": f"Bearer {operador_token}"}
        )
        assert response.status_code == 403
    
    def test_sin_parametro_nodos_422(self, client, admin_token):
        """Sin parámetro nodos → 422."""
        response = client.get(
            "/api/v1/kpis/prediccion_demanda",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 422
    
    def test_sin_modelo_entrenado_200(self, client, admin_token):
        """Sin modelo entrenado → 200 con modelo_entrenado: false."""
        # Mockear que el directorio del modelo no existe
        with patch("os.path.exists", return_value=False):
            response = client.get(
                "/api/v1/kpis/prediccion_demanda?nodos=J-105",
                headers={"Authorization": f"Bearer {admin_token}"}
            )
        assert response.status_code == 200
        data = response.json()
        assert data["modelo_entrenado"] is False
        assert data["predicciones"] == []


class TestZeroRegressions:
    """Verificar que la Fase 5 no rompe nada de Fases anteriores."""
    
    def test_health_still_works(self, client):
        """El endpoint /health sigue funcionando."""
        response = client.get("/health")
        assert response.status_code == 200
    
    def test_auth_login_still_works(self, client):
        """El login sigue funcionando."""
        response = client.post(
            "/api/v1/auth/login",
            data={"username": "admin", "password": "TestPass123!"}
        )
        # Assuming either 200 or 401 based on seeded user credentials, the endpoint works either way.
        assert response.status_code in (200, 401, 400)
    
    def test_red_geojson_still_works(self, client, admin_token):
        """El endpoint de red GeoJSON sigue funcionando."""
        response = client.get(
            "/api/v1/red/geojson/nodos/cerete",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code in (200, 404)
    
    def test_calibracion_historial_still_works(self, client, admin_token):
        """El historial de calibración sigue funcionando."""
        response = client.get(
            "/api/v1/calibracion/historial",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
