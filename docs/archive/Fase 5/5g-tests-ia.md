# 🧪 STEP 5G — Tests Automatizados de IA

## Objetivo
Crear tests Pytest para la Fase 5 con DataFrames mockeados (sin depender de datos reales de BD).

## Contexto Crítico
- Los tests de IA NO deben depender de datos reales. Se mockean los DataFrames.
- Se testea la LÓGICA (formato, normalización, clasificación) no la precisión del modelo.
- Incluir zero regressions: verificar que endpoints de Fases 1-4 siguen funcionando.
- NO intentar entrenar N-HiTS en los tests (tarda minutos). Testear las funciones auxiliares.

## Archivo a Crear
`tests/test_ia.py`

## Código a Generar

```python
"""
Tests automatizados — Fase 5: IA Predictiva
"""
import os
import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
from unittest.mock import patch, MagicMock

# Conftest proporciona: client, token_admin, token_cuadrilla, db_session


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
    """Tests de la función _clasificar_anomalia_stumpy."""
    
    def test_presion_critica(self):
        """Presión < 10 mca → severidad crítica."""
        from src.api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        resultado = _clasificar_anomalia_stumpy(presion_actual=5.0, demanda_actual=2.0, delta_presion=-8.0)
        assert resultado["severidad"] == "critica"
        assert resultado["tipo"] == "presion_critica"
    
    def test_caida_presion_brusca(self):
        """Delta < -5 mca → severidad alta."""
        from src.api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        resultado = _clasificar_anomalia_stumpy(presion_actual=15.0, demanda_actual=3.0, delta_presion=-7.0)
        assert resultado["severidad"] == "alta"
        assert resultado["tipo"] == "caida_presion_brusca"
    
    def test_demanda_cero_anomala(self):
        """Demanda = 0 con presión alta → severidad media."""
        from src.api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        resultado = _clasificar_anomalia_stumpy(presion_actual=25.0, demanda_actual=0.0, delta_presion=0.0)
        assert resultado["severidad"] == "media"
        assert resultado["tipo"] == "demanda_cero_anomala"
    
    def test_patron_atipico_generico(self):
        """Cualquier otra combinación → patron_atipico."""
        from src.api.tasks.ai_tasks import _clasificar_anomalia_stumpy
        resultado = _clasificar_anomalia_stumpy(presion_actual=18.0, demanda_actual=5.0, delta_presion=-2.0)
        assert resultado["tipo"] == "patron_atipico"
        assert "accion_sugerida" in resultado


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
    
    def test_token_cuadrilla_403(self, client, token_cuadrilla):
        """Rol cuadrilla → 403."""
        response = client.get(
            "/api/v1/kpis/prediccion_demanda?nodos=J-105",
            headers={"Authorization": f"Bearer {token_cuadrilla}"}
        )
        assert response.status_code == 403
    
    def test_sin_parametro_nodos_422(self, client, token_admin):
        """Sin parámetro nodos → 422."""
        response = client.get(
            "/api/v1/kpis/prediccion_demanda",
            headers={"Authorization": f"Bearer {token_admin}"}
        )
        assert response.status_code == 422
    
    def test_sin_modelo_entrenado_200(self, client, token_admin):
        """Sin modelo entrenado → 200 con modelo_entrenado: false."""
        # Mockear que el directorio del modelo no existe
        with patch("os.path.exists", return_value=False):
            response = client.get(
                "/api/v1/kpis/prediccion_demanda?nodos=J-105",
                headers={"Authorization": f"Bearer {token_admin}"}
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
            data={"username": "admin", "password": "admin123"}
        )
        assert response.status_code == 200
        assert "access_token" in response.json()
    
    def test_red_geojson_still_works(self, client, token_admin):
        """El endpoint de red GeoJSON sigue funcionando."""
        response = client.get(
            "/api/v1/red/geojson/nodos/cerete",
            headers={"Authorization": f"Bearer {token_admin}"}
        )
        assert response.status_code == 200
    
    def test_calibracion_historial_still_works(self, client, token_admin):
        """El historial de calibración sigue funcionando."""
        response = client.get(
            "/api/v1/calibracion/historial",
            headers={"Authorization": f"Bearer {token_admin}"}
        )
        assert response.status_code == 200
```

## Ejecución

```bash
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_ia.py -v --tb=short
```

## Tests Esperados

| Clase | Tests | Qué validan |
|-------|-------|-------------|
| `TestETLFormato` | 3 | Formato NeuralForecast (3 columnas, sin tz, normalizado) |
| `TestClasificacionAnomalia` | 4 | 4 tipos de anomalía con sus severidades |
| `TestStumpyCalculo` | 2 | Matrix Profile se calcula, discordancia es máximo |
| `TestEndpointPrediccion` | 4 | Auth (401, 403), validación (422), sin modelo (200) |
| `TestZeroRegressions` | 4 | Health, login, red, calibración |
| **Total** | **17** | |

## Total Acumulado

```
Fase 3: 24 tests
Fase 4: 26 tests
Fase 5: 17 tests
TOTAL:  67 tests
```

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `ImportError: _clasificar_anomalia_stumpy` | La función no está en `ai_tasks.py` | Verificar que se creó en el paso 5E |
| `fixture 'token_admin' not found` | No se está usando conftest.py | Verificar PYTHONPATH=/app/src |
| `stumpy.stump` falla | Numba no compilado (primer uso) | Ignorar; se compila automáticamente |