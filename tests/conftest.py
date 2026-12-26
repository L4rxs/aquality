"""
conftest.py — Fixtures compartidas para tests de Aquality Fase 7.5
Ejecutar dentro del contenedor:
    docker compose exec -e PYTHONPATH=/app/src api python -m pytest tests/ -v
"""

import os
import sys

# F13: las pruebas preparan datos directamente en la base (modo sistema, sin RLS). Las
# peticiones a la API fijan la organización del usuario como en producción, y las
# pruebas de aislamiento cambian el modo de forma explícita (tests/test_f13_*).
os.environ.setdefault("RLS_POR_DEFECTO", "sistema")

# Inyecta /app/src al path para que pytest resuelva 'from api.core...' dentro de Docker
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

import hashlib
import uuid
from contextlib import contextmanager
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
        rol_row = db.execute(text("SELECT id FROM roles WHERE name='admin' LIMIT 1")).fetchone()
        rol_id = rol_row[0] if rol_row else 1

        db.execute(
            text("""
            INSERT INTO users (role_id, username, email, full_name, hashed_password, is_active)
            VALUES (:rol_id, :user, :email, :nombre, :pwd, TRUE)
            ON CONFLICT (username) DO UPDATE SET hashed_password = EXCLUDED.hashed_password, is_active = TRUE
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
        rol_id = db.execute(text("SELECT id FROM roles WHERE name = 'operador'")).scalar()
        db.execute(
            text("""
            INSERT INTO users (username, email, hashed_password, role_id, is_active)
            VALUES (:u, :e, :h, :r, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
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


class ModeloActivo:
    """El modelo activo de una red según el repositorio de modelos (F11), usable como ruta."""

    def __init__(self, codigo: str) -> None:
        self.codigo = codigo

    def ruta(self) -> Path:
        from api.tasks.modelo_activo import ruta_activa

        return ruta_activa(self.codigo)

    def __fspath__(self) -> str:
        return str(self.ruta())

    def __str__(self) -> str:
        return str(self.ruta())

    def read_bytes(self) -> bytes:
        return self.ruta().read_bytes()


@contextmanager
def almacen_temporal(tmp_path, monkeypatch):
    """
    F11: almacén de objetos local en tmp_path, con los modelos de todas las redes.

    Copia al almacén temporal los objetos de los modelos registrados (direccionados
    por contenido), así cualquier red se sigue simulando. Al salir, el puntero de
    la versión activa de cada red vuelve al que tenía y se borran las versiones
    creadas durante la prueba: ninguna aprobación de prueba cambia el modelo de
    las demás.
    """
    from api.services import almacen as almacen_mod

    almacen_mod.reiniciar()
    with SessionLocal() as s:
        maximo = s.execute(text("SELECT COALESCE(MAX(id), 0) FROM model_versions")).scalar_one()
        previos = dict(s.execute(text("SELECT id, model_version_id AS modelo_version_id FROM networks")).all())
        claves = [r[0] for r in s.execute(text("SELECT DISTINCT object_key AS clave_objeto FROM model_versions"))]
    origen = almacen_mod.almacen()
    objetos = {c: origen.leer(c) for c in claves if origen.existe(c)}
    raiz = tmp_path / "almacen"
    monkeypatch.setenv("ALMACEN_TIPO", "local")
    monkeypatch.setenv("ALMACEN_DIR", str(raiz))
    monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache_objetos"))
    almacen_mod.reiniciar()
    destino = almacen_mod.almacen()
    for clave, datos in objetos.items():
        destino.guardar(clave, datos, inmutable=True)
    try:
        yield raiz
    finally:
        with SessionLocal() as s:
            for red_id, vid in previos.items():
                s.execute(text("UPDATE networks SET model_version_id = :v WHERE id = :r"), {"v": vid, "r": red_id})
            s.execute(text("DELETE FROM model_versions WHERE id > :m"), {"m": maximo})
            s.commit()
        almacen_mod.reiniciar()


@pytest.fixture
def almacen_aislado(tmp_path, monkeypatch):
    """Almacén de objetos temporal para una prueba (ver `almacen_temporal`)."""
    with almacen_temporal(tmp_path, monkeypatch) as raiz:
        yield raiz


@pytest.fixture
def calibracion_aislada(tmp_path, monkeypatch):
    """
    Aísla la calibración del repositorio y del worker Celery:
    - F11: almacén de objetos en tmp_path (`almacen_temporal`); el puntero de la
      versión activa se restaura al final.
    - celery_app.send_task: el pipeline de calibración se ejecuta EN ESTE
      PROCESO (con el almacén temporal) en vez de ir al worker, que no ve
      los monkeypatch. Las demás tareas no se envían (devuelven un id falso).
    """
    import api.tasks.calibration as cal
    from core.celery_app import celery_app

    monkeypatch.setattr(cal, "DIR_TRABAJO_CALIBRACION", str(tmp_path / "trabajo"))
    ejecuciones = []

    def send_task_local(name, args=None, kwargs=None, **_opts):
        tid = f"local-{uuid.uuid4()}"
        if name == "api.tasks.calibration.run_calibration_pipeline":
            ejecuciones.append(cal.run_calibration_pipeline(*(args or []), **(kwargs or {})))
        return SimpleNamespace(id=tid)

    monkeypatch.setattr(celery_app, "send_task", send_task_local)
    with almacen_temporal(tmp_path, monkeypatch) as raiz:
        yield SimpleNamespace(
            almacen=raiz,
            calibrados=raiz / "org" / "1" / "calibrados",  # F13: prefijo de la organización inicial
            ejecuciones=ejecuciones,
            activo=ModeloActivo("cerete"),
        )
