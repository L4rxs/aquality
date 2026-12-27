# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0b: time limit of the API queries (``DB_STATEMENT_TIMEOUT_MS``).

Only the API process applies it. Workers, ``init``, migrations and backups run without a limit, also
when they start inside the ``api`` container with its variables.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.core import rls
from api.core.connection import build_engine
from api.core.database import DATABASE_URL, limit_statements
from api.core.errors import is_statement_timeout
from api.schemas.alerts import AlertCreate
from api.services import alerts, tiles
from core.config import Settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def limited_engine():
    engine = build_engine(DATABASE_URL, pool_size=2)
    limit_statements(200, engine)
    rls.install(engine)
    yield engine
    engine.dispose()


def _limit_seen_by(code: str, **env: str) -> str:
    """Limit of a connection of the shared engine in a new process that runs ``code`` first."""
    r = subprocess.run(
        [
            sys.executable,
            "-c",
            f"{code}\nfrom sqlalchemy import text\nfrom api.core.database import engine\n"
            "with engine.connect() as c: print('LIMITE', c.execute(text('SHOW statement_timeout')).scalar())",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": "src:.", **env},
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout.split("LIMITE ")[1].strip()


class TestLimit:
    @pytest.mark.parametrize("context", [rls.SYSTEM, rls.for_organization(1, 1), rls.CLOSED], ids=lambda c: c.mode)
    def test_cuts_the_long_query_in_every_rls_mode(self, limited_engine, context):
        """In organization mode the role changes with set_config('role'): the limit must hold there too."""
        with rls.context(context), limited_engine.connect() as c:
            assert c.execute(text("SELECT 1")).scalar() == 1
            with pytest.raises(DBAPIError) as error:
                c.execute(text("SELECT pg_sleep(5)"))
            assert is_statement_timeout(error.value)
            c.rollback()
            assert c.execute(text("SELECT 1")).scalar() == 1  # the connection is still good

    def test_a_long_operation_can_raise_its_own_limit(self, limited_engine):
        with rls.context(rls.SYSTEM), limited_engine.connect() as c:
            c.execute(text("SET LOCAL statement_timeout = 0"))
            c.execute(text("SELECT pg_sleep(0.4)"))
            c.rollback()
            assert c.execute(text("SHOW statement_timeout")).scalar() == "200ms"

    def test_the_connection_options_do_not_grow(self, limited_engine):
        for _ in range(3):
            limited_engine.dispose()
            with limited_engine.connect() as c:
                options = c.connection.dbapi_connection.info.get_parameters()["options"]  # type: ignore[union-attr]
        assert options.count("statement_timeout") == 1

    def test_zero_means_without_limit(self):
        engine = build_engine(DATABASE_URL, pool_size=1)
        limit_statements(0, engine)
        with engine.connect() as c:
            assert c.execute(text("SHOW statement_timeout")).scalar() == "0"
        engine.dispose()


class TestWhoAppliesIt:
    def test_the_api_30_seconds_by_default(self):
        assert Settings.model_fields["db_statement_timeout_ms"].default == 30_000
        assert _limit_seen_by("import api.main", DB_STATEMENT_TIMEOUT_MS="30000") == "30s"

    def test_the_api_reads_it_from_the_environment(self):
        assert _limit_seen_by("import api.main", DB_STATEMENT_TIMEOUT_MS="45000") == "45s"

    @pytest.mark.parametrize(
        "code",
        [
            "import core.celery_app",
            "import scripts.initialize_platform",
            "import scripts.migrations",
            "import scripts.backup",
        ],
    )
    def test_workers_init_migrations_and_backup_without_limit(self, code):
        """Even with the variable set, as when the backup runs inside the api container."""
        assert _limit_seen_by(code, DB_STATEMENT_TIMEOUT_MS="30000") == "0"


class TestAnswer:
    @staticmethod
    def _cut(db, *_args, **_kwargs):
        db.execute(text("SET LOCAL statement_timeout = '50ms'"))
        db.execute(text("SELECT pg_sleep(5)"))

    def test_503_with_a_clear_message_in_spanish(self, client, admin_token, monkeypatch):
        monkeypatch.setattr(tiles, "authorize", lambda *_a: None)
        monkeypatch.setattr(tiles, "render", self._cut)
        r = client.get(
            "/api/v1/tiles/mvt_network_nodes/1/0/0?network=1", headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert r.status_code == 503
        assert r.headers["content-type"].startswith("application/problem+json")
        assert "tardó demasiado" in r.json()["detail"]
        assert "pg_sleep" not in r.text and "statement" not in r.text

    def test_other_database_errors_are_still_500(self, admin_token, monkeypatch):
        from api.main import app

        monkeypatch.setattr(tiles, "authorize", lambda *_a: None)
        monkeypatch.setattr(tiles, "render", lambda db, *_a, **_k: db.execute(text("SELECT 1/0")))
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get(
                "/api/v1/tiles/mvt_network_nodes/1/0/0?network=1", headers={"Authorization": f"Bearer {admin_token}"}
            )
        assert r.status_code == 500 and "division" not in r.text

    def test_creating_an_alert_does_not_hide_it_as_500(self, db):
        class Slow:
            rollback = staticmethod(db.rollback)

            @staticmethod
            def execute(*_a, **_k):
                TestAnswer._cut(db)

        alert = AlertCreate.model_construct(
            network_id=1, node_id="N", type="presion_baja", severity="alta", description="x"
        )
        with pytest.raises(DBAPIError) as error:
            alerts.create(Slow(), alert, {"id": 1, "username": "x"})  # type: ignore[arg-type]
        assert is_statement_timeout(error.value)
