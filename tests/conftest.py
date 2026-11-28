"""
conftest.py — Fixtures compartidas para tests de Aquality Fase 7.5
Ejecutar dentro del contenedor:
    docker compose exec -e PYTHONPATH=/app/src api python -m pytest tests/ -v
"""

import os
import sys

# Inyecta /app/src al path para que pytest resuelva 'from api.core...' dentro de Docker
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

import hashlib
import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.auth_util import token_para


@pytest.fixture(scope="session")
def client():
    from api.main import app

    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture(autouse=True)
def limpiar_bloqueos_login():
    """
    El límite de intentos de login (F2) vive en Redis y cuenta por IP: todas
    las peticiones del TestClient salen de la misma IP ("testclient"). Se
    limpian los contadores para que los fallos de un test no bloqueen el
    login de otro.
    """
    from api.core.sesiones import cliente_redis

    cli = cliente_redis()
    for clave in cli.scan_iter("aq:login:fallos:*"):
        cli.delete(clave)
    yield


@pytest.fixture(autouse=True)
def clear_client_cookies(client):
    """
    Garantiza aislamiento de cookies HttpOnly entre tests.

    Problema resuelto: En Fase 7.5/8, el backend migró JWT a cookies HttpOnly.
    Con scope="session", el TestClient retenía cookies de tests anteriores,
    causando falsos negativos en tests que esperaban 401/403 (recibían 200 OK
    porque el cliente ya estaba autenticado).

    Solución: Limpiar cookies antes Y después de cada test (autouse=True).
    Mantiene performance de scope="session" sin contaminación cruzada.
    """
    client.cookies.clear()
    yield
    client.cookies.clear()


@pytest.fixture(scope="session")
def admin_token(client):
    """Crea un usuario admin de prueba efímero y retorna un token JWT válido."""
    test_user = "test_admin_75"
    test_pass = "SecureTestPass75!"

    # 1. Insertar/actualizar usuario directamente en la BD de prueba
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

    # 2. Login con las credenciales recién creadas
    resp = client.post("/api/v1/auth/login", data={"username": test_user, "password": test_pass})
    assert resp.status_code == 200, f"Login falló: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="session")
def operador_token(client):
    """Token de un usuario con rol `operador` (el rol de la cuadrilla en la tabla roles)."""
    test_user = "test_operador_75"
    test_pass = "SecureOperadorPass75!"

    with SessionLocal() as db:
        rol_id = db.execute(text("SELECT id FROM roles WHERE nombre = 'operador'")).scalar()
        db.execute(
            text("""
            INSERT INTO usuarios (username, email, hashed_password, rol_id, activo)
            VALUES (:u, :e, :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET rol_id = EXCLUDED.rol_id, activo = TRUE
        """),
            {
                "u": test_user,
                "e": "test_operador@test.local",
                "h": hash_password(test_pass),
                "r": rol_id,
            },
        )
        db.commit()

    # Sesión real (F2): el token lleva el sid de una sesión viva en Redis
    return token_para(test_user)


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


# =============================================================================
# Semana 2: protección de los modelos activos y calibración aislada
# =============================================================================

_RAIZ = Path(__file__).resolve().parent.parent
_MODELOS = _RAIZ / "epanet" / "modelos"


def _huellas_modelos() -> dict:
    return {
        str(p.relative_to(_RAIZ)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(_MODELOS.glob("*/red_activa.inp"))
    }


@pytest.fixture(scope="session", autouse=True)
def guard_modelos_activos():
    """Falla la suite si algún test (o el worker Celery) modifica un red_activa.inp real."""
    antes = _huellas_modelos()
    yield
    despues = _huellas_modelos()
    cambiados = [k for k in antes if antes[k] != despues.get(k)]
    assert not cambiados, f"Los tests modificaron modelos activos reales: {cambiados}"


@pytest.fixture
def calibracion_aislada(tmp_path, monkeypatch):
    """
    Aísla la calibración del repositorio y del worker Celery:
    - INP_DIR / INP_BACKUP_DIR del pipeline → copias en tmp_path.
    - CALIBRATION_TMP_DIR → tmp_path.
    - celery_app.send_task: el pipeline de calibración se ejecuta EN ESTE
      PROCESO (con las rutas parcheadas) en vez de ir al worker, que no ve
      los monkeypatch. Las demás tareas no se envían (devuelven un id falso).
    """
    import api.tasks.calibration as cal
    from core.celery_app import celery_app

    modelos = tmp_path / "modelos"
    calibrados = tmp_path / "calibrados"
    for codigo in ("cerete",):
        (modelos / codigo).mkdir(parents=True)
        shutil.copy2(_MODELOS / codigo / "red_activa.inp", modelos / codigo / "red_activa.inp")
    calibrados.mkdir()

    monkeypatch.setattr(cal, "INP_DIR", str(modelos))
    monkeypatch.setattr(cal, "INP_BACKUP_DIR", str(calibrados))
    monkeypatch.setenv("CALIBRATION_TMP_DIR", str(tmp_path / "csv"))

    ejecuciones = []

    def send_task_local(name, args=None, kwargs=None, **_opts):
        tid = f"local-{uuid.uuid4()}"
        if name == "api.tasks.calibration.run_calibration_pipeline":
            ejecuciones.append(cal.run_calibration_pipeline(*(args or []), **(kwargs or {})))
        return SimpleNamespace(id=tid)

    monkeypatch.setattr(celery_app, "send_task", send_task_local)
    return SimpleNamespace(
        modelos=modelos, calibrados=calibrados, ejecuciones=ejecuciones, activo=modelos / "cerete" / "red_activa.inp"
    )
