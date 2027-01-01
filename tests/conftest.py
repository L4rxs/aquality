"""
conftest.py — Shared fixtures of the Aquality tests.
Run inside the container:
    docker compose exec -e PYTHONPATH=/app/src api python -m pytest tests/ -v
"""

import os
import sys

# F13: the tests prepare data straight in the database (system mode, no RLS). The API requests set the user's
# organization as in production, and the isolation tests change the mode explicitly (tests/test_f13_*).
os.environ.setdefault("RLS_POR_DEFECTO", "sistema")

# Adds /app/src to the path so pytest resolves 'from api.core...' inside Docker
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

import hashlib
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.security import hash_password
from tests.assistant_env import stack  # noqa: F401 - fixture of the assistant tests (E3a)
from tests.auth_util import ADMIN_PASSWORD, token_for
from tests.english_api import PRINTED_VERIFICATION_PATH, spanish_keys


def _check_language(response: httpx.Response) -> None:
    if not response.request.url.path.startswith("/api/"):
        return
    if response.request.url.path.startswith(PRINTED_VERIFICATION_PATH.split("{", 1)[0]):
        return  # address printed in delivered PDFs: its answer is frozen with Spanish keys (test_f27_signature)
    if "json" not in response.headers.get("content-type", "") or not response.read():
        return
    if found := sorted(set(spanish_keys(response.json()))):
        request = response.request
        raise AssertionError(f"{request.method} {request.url.path} responde con claves en español: {found[:10]}")


@pytest.fixture(scope="session", autouse=True)
def english_api_responses():
    """E0i4: every JSON response any test receives has its keys in English."""
    original = TestClient.send

    def send(self, request, **options):
        response = original(self, request, **options)
        _check_language(response)
        return response

    TestClient.send = send
    yield
    TestClient.send = original


@pytest.fixture(scope="session")
def client():
    from api.main import app

    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture(autouse=True)
def clear_login_lockouts():
    """
    The login attempt limit (F2) lives in Redis and counts per IP: every TestClient
    request comes from the same IP ("testclient"). The counters are cleared so the
    failures of one test do not lock the login of another.
    """
    from api.core.sessions import redis_client

    cli = redis_client()
    for key in cli.scan_iter("aq:login:fallos:*"):
        cli.delete(key)
    yield


@pytest.fixture(autouse=True)
def clear_client_cookies(client):
    """
    Guarantees isolation of HttpOnly cookies between tests.

    In Phase 7.5/8 the backend moved the JWT to HttpOnly cookies. With scope="session" the
    TestClient kept cookies of earlier tests, so tests that expected 401/403 received 200 OK
    (the client was already authenticated). Cookies are cleared before AND after each test
    (autouse=True), which keeps the speed of scope="session" without cross-contamination.
    """
    client.cookies.clear()
    yield
    client.cookies.clear()


@pytest.fixture(scope="session")
def admin_token(client):
    """Creates a short-lived test admin and returns a valid JWT token."""
    test_user = "test_admin_75"
    test_pass = ADMIN_PASSWORD

    # 1. Insert/update the user straight in the test database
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

    # 2. Log in with the credentials just created
    resp = client.post("/api/v1/auth/login", data={"username": test_user, "password": test_pass})
    assert resp.status_code == 200, f"Login falló: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="session")
def operator_token(client):
    """Token of a user with the `operador` role (the crew's role in the roles table)."""
    test_user = "test_operador_75"
    test_pass = "SecureOperadorPass75!"

    with SessionLocal() as db:
        role_id = db.execute(text("SELECT id FROM roles WHERE name = 'operador'")).scalar()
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
                "r": role_id,
            },
        )
        db.commit()

    # Real session (F2): the token carries the sid of a live session in Redis
    return token_for(test_user)


@pytest.fixture(scope="session")
def valid_csv():
    """CSV with real coordinates of Cereté nodes."""
    content = (
        "conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud\n"
        "TEST-CAL-001,4,2025,18.40,8.886,-75.813\n"
        "TEST-CAL-002,4,2025,22.15,8.889,-75.806\n"
        "TEST-CAL-003,4,2025,15.80,8.887,-75.803\n"
    )
    return ("test_valido.csv", content.encode("utf-8"), "text/csv")


@pytest.fixture(scope="session")
def csv_without_columns():
    content = "conexion_id,consumo_m3\nTEST,10.0\n"
    return ("test_mal.csv", content.encode("utf-8"), "text/csv")


@pytest.fixture(scope="session")
def csv_negative_consumption():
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
# Week 2: protection of the active models and isolated calibration
# =============================================================================

_ROOT = Path(__file__).resolve().parent.parent
_MODELS = _ROOT / "epanet" / "modelos"


def _model_fingerprints() -> dict:
    return {
        str(p.relative_to(_ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(_MODELS.glob("*/red_activa.inp"))
    }


@pytest.fixture(scope="session", autouse=True)
def guard_active_models():
    """Fails the suite if any test (or the Celery worker) changes a real red_activa.inp."""
    before = _model_fingerprints()
    yield
    after = _model_fingerprints()
    changed = [k for k in before if before[k] != after.get(k)]
    assert not changed, f"Los tests modificaron modelos activos reales: {changed}"


class ActiveModel:
    """The active model of a network according to the model repository (F11), usable as a path."""

    def __init__(self, code: str) -> None:
        self.code = code

    def path(self) -> Path:
        from api.tasks.active_model import active_path

        return active_path(self.code)

    def __fspath__(self) -> str:
        return str(self.path())

    def __str__(self) -> str:
        return str(self.path())

    def read_bytes(self) -> bytes:
        return self.path().read_bytes()


@contextmanager
def temporary_storage(tmp_path, monkeypatch):
    """
    F11: local object storage in tmp_path, with the models of every network.

    It copies to the temporary storage the objects of the recorded models (addressed by
    content), so any network can still be simulated. On exit, the active version pointer of
    each network goes back to what it was and the versions created during the test are deleted:
    no approval in a test changes the model of the others.
    """
    from api.services import storage as storage_mod

    storage_mod.reset()
    with SessionLocal() as s:
        maximum = s.execute(text("SELECT COALESCE(MAX(id), 0) FROM model_versions")).scalar_one()
        previous_items = dict(s.execute(text("SELECT id, model_version_id FROM networks")).all())
        keys = [r[0] for r in s.execute(text("SELECT DISTINCT object_key FROM model_versions"))]
    source = storage_mod.storage()
    objects = {c: source.read(c) for c in keys if source.exists(c)}
    root = tmp_path / "almacen"
    monkeypatch.setenv("ALMACEN_TIPO", "local")
    monkeypatch.setenv("ALMACEN_DIR", str(root))
    monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache_objetos"))
    storage_mod.reset()
    destination = storage_mod.storage()
    for key, data in objects.items():
        destination.save(key, data, immutable=True)
    try:
        yield root
    finally:
        with SessionLocal() as s:
            for network_id, vid in previous_items.items():
                s.execute(text("UPDATE networks SET model_version_id = :v WHERE id = :r"), {"v": vid, "r": network_id})
            s.execute(text("DELETE FROM model_versions WHERE id > :m"), {"m": maximum})
            s.commit()
        storage_mod.reset()


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    """Temporary object storage for one test (see `temporary_storage`)."""
    with temporary_storage(tmp_path, monkeypatch) as root:
        yield root


@pytest.fixture
def isolated_calibration(tmp_path, monkeypatch):
    """
    Isolates the calibration from the repository and from the Celery worker:
    - F11: object storage in tmp_path (`temporary_storage`); the active version pointer is
      restored at the end.
    - celery_app.send_task: the calibration pipeline runs IN THIS PROCESS (with the temporary
      storage) instead of going to the worker, which does not see the monkeypatches. The other
      tasks are not sent (they return a fake id).
    """
    import api.tasks.calibration as cal
    from core.celery_app import celery_app

    monkeypatch.setattr(cal, "CALIBRATION_WORK_DIR", str(tmp_path / "trabajo"))
    executions = []

    def send_task_local(name, args=None, kwargs=None, **_opts):
        tid = f"local-{uuid.uuid4()}"
        if name == "api.tasks.calibration.run_calibration_pipeline":
            executions.append(cal.run_calibration_pipeline(*(args or []), **(kwargs or {})))
        return SimpleNamespace(id=tid)

    monkeypatch.setattr(celery_app, "send_task", send_task_local)
    with temporary_storage(tmp_path, monkeypatch) as root:
        yield SimpleNamespace(
            storage=root,
            calibrated=root / "org" / "1" / "calibrados",  # F13: prefix of the initial organization
            runs=executions,
            active_model=ActiveModel("cerete"),
        )
