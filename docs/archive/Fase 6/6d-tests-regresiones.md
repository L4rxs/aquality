# Workflow: Fase 6D - Tests Pytest y Regresiones

## Trigger
`/run-6d`

## Contexto
Ejecuta DESPUÉS de validar 6C. **NO SE PERMITE AVANZAR AL RESUMEN FINAL SIN QUE ESTE TEST PASE AL 100%.**

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `tests/test_fase6.py`
```python
import pytest
from fastapi.testclient import TestClient
from src.api.main import app

client = TestClient(app)

@pytest.fixture
def token_admin():
    res = client.post("/api/v1/auth/login", data={"username": "admin", "password": "CambiaEstaContrasena2025!"})
    return res.json().get("access_token")

@pytest.fixture
def auth_headers(token_admin):
    return {"Authorization": f"Bearer {token_admin}"}

# --- TESTS FASE 6A ---
def test_balance_ianc_401_sin_token():
    res = client.get("/api/v1/balance/ianc")
    assert res.status_code == 401

def test_balance_ianc_200_con_token(auth_headers):
    res = client.get("/api/v1/balance/ianc", headers=auth_headers)
    assert res.status_code == 200
    assert "datos" in res.json()

# --- TESTS FASE 6B ---
def test_calidad_cloro_401_sin_token():
    res = client.get("/api/v1/calidad/cloro?municipio=cerete")
    assert res.status_code == 401

def test_calidad_cloro_200_estructura(auth_headers):
    res = client.get("/api/v1/calidad/cloro?municipio=cerete", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "total" in data
    assert "datos" in data

# --- TESTS FASE 6C ---
def test_reportes_historial_200(auth_headers):
    res = client.get("/api/v1/reportes/historial", headers=auth_headers)
    assert res.status_code == 200

def test_reportes_trigger_200(auth_headers):
    res = client.post("/api/v1/reportes/semanal?municipio=cerete", headers=auth_headers)
    assert res.status_code == 200

# --- ZERO REGRESSIONS (Fases 1 a 5) ---
def test_zero_regression_health():
    res = client.get("/health")
    assert res.status_code == 200

def test_zero_regression_auth_login():
    res = client.post("/api/v1/auth/login", data={"username": "admin", "password": "CambiaEstaContrasena2025!"})
    assert res.status_code == 200
    assert "access_token" in res.json()

def test_zero_regression_red_geojson(auth_headers):
    res = client.get("/api/v1/red/nodos", headers=auth_headers)
    assert res.status_code == 200

def test_zero_regression_calibracion_historial(auth_headers):
    res = client.get("/api/v1/calibracion/historial", headers=auth_headers)
    assert res.status_code == 200

def test_zero_regression_kpis_ia(auth_headers):
    res = client.get("/api/v1/kpis/prediccion_demanda?nodos=J-1", headers=auth_headers)
    assert res.status_code == 200
```

### 2. EJECUCIÓN OBLIGATORIA
El agente DEBE ejecutar este comando exacto en la terminal y esperar el resultado:
```bash
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase6.py -v --tb=short
```
**Si hay errores:**
1. Leer el traceback.
2. Corregir el código en los archivos correspondientes.
3. Volver a ejecutar el comando.
4. **NO GENERAR EL REPORTE FINAL HASTA QUE TODOS DIGAN "PASSED".**

## Output Esperado
* **Archivo creado:** `tests/test_fase6.py`
* **Salida de terminal:** `X passed in X.XXs`