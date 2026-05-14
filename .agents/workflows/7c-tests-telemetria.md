# Workflow: Fase 7C - Tests Pytest y Zero Regressions
## Trigger
`/run-7c`
## Contexto
Ejecuta tras validar 7B. Crea suite de tests y garantiza cero regresiones.
## Tareas de Código a Generar (OBLIGATORIO)
### 1. Crear `tests/test_fase7.py`
```python
import pytest
from fastapi.testclient import TestClient
from src.api.main import app
client = TestClient(app)
@pytest.fixture
def token():
    res = client.post("/api/v1/auth/login", data={"username": "admin", "password": "admin123"})
    return res.json().get("access_token")
@pytest.fixture
def auth(token): return {"Authorization": f"Bearer {token}"}

def test_ingesta_401(): assert client.post("/api/v1/telemetria/ingesta").status_code == 401
def test_ingesta_200(auth):
    body = [{"municipio_id":1,"nodo_id":"J-1","timestamp":"2026-01-01T00:00:00Z","tipo_sensor":"presion","valor":20.0}]
    res = client.post("/api/v1/telemetria/ingesta", json=body, headers=auth)
    assert res.status_code == 200
    assert "recibidos" in res.json()
def test_fusion_200(auth):
    res = client.get("/api/v1/telemetria/fusion/J-1?municipio_id=1", headers=auth)
    assert res.status_code == 200
    assert "datos" in res.json()

# TESTS ADICIONALES DE ROBUSTEZ
def test_ingesta_fuera_rango(auth):
    """Valida que sensores rotos no rompen el batch, solo marcan calidad_dato"""
    body = [{"municipio_id":1,"nodo_id":"J-1","timestamp":"2026-01-01T00:00:00Z","tipo_sensor":"presion","valor":999.0}]
    res = client.post("/api/v1/telemetria/ingesta", json=body, headers=auth)
    assert res.status_code == 200
    assert res.json()["recibidos"] == 1

def test_ingesta_array_vacio(auth):
    """Valida rechazo explícito de payloads sin datos"""
    res = client.post("/api/v1/telemetria/ingesta", json=[], headers=auth)
    assert res.status_code == 400

# ZERO REGRESSIONS (F1-F6)
def test_zr_health(): assert client.get("/health").status_code == 200
def test_zr_auth(): assert client.post("/api/v1/auth/login", data={"username":"admin","password":"admin123"}).status_code == 200
def test_zr_kpis(auth): assert client.get("/api/v1/kpis/prediccion_demanda?nodos=J-1", headers=auth).status_code == 200
def test_zr_balance(auth): assert client.get("/api/v1/balance/ianc", headers=auth).status_code == 200
```
### 2. EJECUCIÓN OBLIGATORIA
`docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase7.py -v --tb=short`
🛑 Si falla: corregir código, reejecutar. NO generar reporte hasta 100% passed.
📄 Generar `07-fase7-resumen.md` al finalizar.