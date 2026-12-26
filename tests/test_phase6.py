import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clear_module_client_cookies():
    """Guarantees cookie isolation in the local TestClient of this module."""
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

    # 7.5-hardening: unified short-lived credentials
    login_data = {"username": test_user, "password": test_pass}
    res = client.post("/api/v1/auth/login", data=login_data)
    assert res.status_code == 200, f"Login falló: {res.text}"
    return res.json()["access_token"]


@pytest.fixture
def auth_headers(token_admin):
    return {"Authorization": f"Bearer {token_admin}"}


# --- TESTS FASE 6A ---
def test_balance_nrw_401_without_token():
    res = client.get("/api/v1/water-balance/nrw")
    assert res.status_code == 401


def test_balance_nrw_200_with_token(auth_headers):
    res = client.get("/api/v1/water-balance/nrw", headers=auth_headers)
    assert res.status_code == 200
    assert "data" in res.json()


# --- TESTS FASE 6B ---
def test_quality_chlorine_401_without_token():
    res = client.get("/api/v1/quality/chlorine?network_code=cerete")
    assert res.status_code == 401


def test_quality_chlorine_200_structure(auth_headers):
    res = client.get("/api/v1/quality/chlorine?network_code=cerete", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "total" in data
    assert "data" in data


# --- TESTS FASE 6C ---
def test_reports_history_200(auth_headers):
    res = client.get("/api/v1/reports/history", headers=auth_headers)
    assert res.status_code == 200


def test_reports_trigger_200(auth_headers):
    # 7.5-hardening: the report generation may be launched async (202 Accepted)
    res = client.post("/api/v1/reports/weekly?network_code=cerete", headers=auth_headers)
    assert res.status_code in (200, 202)


# --- ZERO REGRESSIONS (Fases 1 a 5) ---
def test_zero_regression_health():
    res = client.get("/health")
    assert res.status_code == 200


def test_zero_regression_auth_login():
    # 7.5-hardening: unified short-lived credentials
    login_data = {"username": "test_admin_75", "password": "SecureTestPass75!"}
    res = client.post("/api/v1/auth/login", data=login_data)
    assert res.status_code == 200, f"Login falló: {res.text}"
    token = res.json()["access_token"]
    assert token


def test_zero_regression_network_geojson(auth_headers):
    res = client.get("/api/v1/network-elements/nodes", headers=auth_headers)
    assert res.status_code == 200


def test_zero_regression_calibration_history(auth_headers):
    res = client.get("/api/v1/calibrations/history?network_code=cerete", headers=auth_headers)
    assert res.status_code == 200
    # Without a network none is assumed (it used to answer Cereté's)
    assert client.get("/api/v1/calibrations/history", headers=auth_headers).status_code == 422


def test_zero_regression_ai_kpis(auth_headers):
    res = client.get("/api/v1/kpis/demand-forecast?nodes=BQ_SAN_JOSE_1", headers=auth_headers)
    assert res.status_code in [200, 404]
