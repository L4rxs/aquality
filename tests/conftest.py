"""
conftest.py — Fixtures compartidas para tests de BlueMetrics Fase 3.
Ejecutar dentro del contenedor:
    docker exec bm_app pytest tests/ -v
PYTHONPATH=/app/src (definido en Dockerfile)
"""
import pytest
from fastapi.testclient import TestClient
from api.core.database import SessionLocal
from api.core.security import create_access_token


@pytest.fixture(scope="session")
def client():
    from api.main import app
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture(scope="session")
def admin_token(client):
    resp = client.post("/api/v1/auth/login", data={"username": "admin", "password": "admin123"})
    assert resp.status_code == 200, f"Login falló: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="session")
def cuadrilla_token(client):
    """
    Token de un usuario con rol cuadrilla (rol_id=4).
    require_role() hace lookup en BD por el sub del token, por eso necesitamos
    un usuario real con ese rol, o bien verificar sólo el 401/403 combinado.
    Si no existe usuario cuadrilla en BD, retorna None (el test lo skipea).
    """
    from sqlalchemy import text
    from api.core.database import SessionLocal
    from api.core.security import hash_password, create_access_token

    db = SessionLocal()
    try:
        # Verificar si existe un usuario con rol cuadrilla
        row = db.execute(
            text("SELECT username FROM usuarios WHERE rol_id = 4 AND activo = true LIMIT 1")
        ).fetchone()

        if row:
            # Usuario real con rol cuadrilla ya existe
            username = row[0]
        else:
            # Crear usuario cuadrilla temporal solo para tests
            username = "test_cuadrilla_pytest"
            existe = db.execute(
                text("SELECT id FROM usuarios WHERE username = :u"),
                {"u": username},
            ).fetchone()
            if not existe:
                db.execute(
                    text("""
                        INSERT INTO usuarios (username, email, hashed_password, rol_id, activo)
                        VALUES (:u, :e, :h, 4, true)
                    """),
                    {"u": username, "e": "test_cuadrilla@test.com",
                     "h": hash_password("TestPass123!")},
                )
                db.commit()

        # Generar token con sub = username cuadrilla real
        token = create_access_token({"sub": username, "rol_id": 4, "user_id": -1})
        return token
    finally:
        db.close()


@pytest.fixture(scope="session")
def csv_valido():
    """CSV con coordenadas reales de nodos Cerete."""
    content = (
        "conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud\n"
        "TEST-CAL-001,4,2025,18.40,8.886,-75.813\n"
        "TEST-CAL-002,4,2025,22.15,8.889,-75.806\n"
        "TEST-CAL-003,4,2025,15.80,8.887,-75.803\n"
    )
    return ("test_valido.csv", content.encode("utf-8"), "text/csv")


@pytest.fixture(scope="session")
def csv_sin_columnas():
    content = "conexion_id,consumo_m3\nTEST,10.0\n"
    return ("test_mal.csv", content.encode("utf-8"), "text/csv")


@pytest.fixture(scope="session")
def csv_consumos_negativos():
    content = "conexion_id,periodo_mes,periodo_ano,consumo_m3\nTEST,1,2025,-5.0\n"
    return ("test_neg.csv", content.encode("utf-8"), "text/csv")


@pytest.fixture(scope="function")
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
