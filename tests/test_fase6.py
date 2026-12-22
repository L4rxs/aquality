import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_module_client_cookies():
    """Garantiza aislamiento de cookies en el TestClient local de este módulo."""
    client.cookies.clear()
    yield
    client.cookies.clear()


@pytest.fixture
def token_admin():
    from sqlalchemy import text

    from api.core.database import SessionLocal
    from api.core.security import hash_password

    test_user = "test_admin_75"
    test_pass = "SecureTestPass75!"

    with SessionLocal() as db:
        rol_row = db.execute(text("SELECT id FROM roles WHERE nombre='admin' LIMIT 1")).fetchone()
        rol_id = rol_row[0] if rol_row else 1
        db.execute(
            text("""
            INSERT INTO usuarios (rol_id, username, email, nombre_completo, hashed_password, activo)
            VALUES (:rol_id, :user, :email, :nombre, :pwd, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password, activo = TRUE
        """),
            {
                "rol_id": rol_id,
                "user": test_user,
                "email": "test@admin.local",
                "nombre": "Test Admin 7.5",
                "pwd": hash_password(test_pass),
            },
        )
        db.commit()

    # 7.5-hardening: Credenciales efímeras unificadas
    login_data = {"username": test_user, "password": test_pass}
    res = client.post("/api/v1/auth/login", data=login_data)
    assert res.status_code == 200, f"Login falló: {res.text}"
    return res.json()["access_token"]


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
    res = client.get("/api/v1/calidad/cloro?red_codigo=cerete")
    assert res.status_code == 401


def test_calidad_cloro_200_estructura(auth_headers):
    res = client.get("/api/v1/calidad/cloro?red_codigo=cerete", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "total" in data
    assert "datos" in data


# --- TESTS FASE 6C ---
def test_reportes_historial_200(auth_headers):
    res = client.get("/api/v1/reportes/historial", headers=auth_headers)
    assert res.status_code == 200


def test_reportes_trigger_200(auth_headers):
    # 7.5-hardening: generación de reporte puede dispararse async (202 Accepted)
    res = client.post("/api/v1/reportes/semanal?red_codigo=cerete", headers=auth_headers)
    assert res.status_code in (200, 202)


# --- ZERO REGRESSIONS (Fases 1 a 5) ---
def test_zero_regression_health():
    res = client.get("/health")
    assert res.status_code == 200


def test_zero_regression_auth_login():
    # 7.5-hardening: Credenciales efímeras unificadas
    login_data = {"username": "test_admin_75", "password": "SecureTestPass75!"}
    res = client.post("/api/v1/auth/login", data=login_data)
    assert res.status_code == 200, f"Login falló: {res.text}"
    token = res.json()["access_token"]
    assert token


def test_zero_regression_red_geojson(auth_headers):
    res = client.get("/api/v1/red/nodos", headers=auth_headers)
    assert res.status_code == 200


def test_zero_regression_calibracion_historial(auth_headers):
    res = client.get("/api/v1/calibracion/historial?red_codigo=cerete", headers=auth_headers)
    assert res.status_code == 200
    # Sin red no se supone ninguna (antes respondía la de Cereté)
    assert client.get("/api/v1/calibracion/historial", headers=auth_headers).status_code == 422


def test_zero_regression_kpis_ia(auth_headers):
    res = client.get("/api/v1/kpis/prediccion_demanda?nodos=BQ_SAN_JOSE_1", headers=auth_headers)
    assert res.status_code in [200, 404]
