"""
Week 4 — Weekly regulatory report (NRW + quality) and /reportes view.

Covers: indicators only with real records (no data → null, never 0), history with SHA-256 and
indicators, download with an integrity and path check, and role control (ingeniero yes, cuadrilla no).
"""

import hashlib
import os
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from api.core.security import hash_password
from api.tasks import report_tasks
from tests.auth_util import token_for

NETWORK = "san_carlos"


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture
def isolated_reports(tmp_path, monkeypatch, db):
    """Temporary REPORTES_DIR; at the end the created reports and data are deleted."""
    monkeypatch.setenv("REPORTES_DIR", str(tmp_path / "reportes"))
    from tests.conftest import temporary_storage

    stack = ExitStack()
    stack.enter_context(temporary_storage(tmp_path, monkeypatch))  # F11: PDF in the temporary storage
    before = {r[0] for r in db.execute(text("SELECT id FROM generated_reports")).fetchall()}
    created_items = {"balance": [], "calidad": []}
    yield created_items
    db.rollback()
    new_items = list({r[0] for r in db.execute(text("SELECT id FROM generated_reports")).fetchall()} - before)
    if new_items:
        # 'bloqueado' reports are immutable by trigger: only the test cleanup disables it
        db.execute(text("ALTER TABLE generated_reports DISABLE TRIGGER trigger_generated_reports_immutable"))
        db.execute(text("DELETE FROM generated_reports WHERE id = ANY(:i)"), {"i": new_items})
        db.execute(text("ALTER TABLE generated_reports ENABLE TRIGGER trigger_generated_reports_immutable"))
    if created_items["balance"]:
        db.execute(text("DELETE FROM water_balance WHERE id = ANY(:i)"), {"i": created_items["balance"]})
    if created_items["calidad"]:
        db.execute(text("DELETE FROM quality_results WHERE id = ANY(:i)"), {"i": created_items["calidad"]})
    db.commit()
    stack.close()


@pytest.fixture(scope="module")
def engineer_token():
    from api.core.database import SessionLocal

    with SessionLocal() as s:
        role = s.execute(text("SELECT id FROM roles WHERE name='ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'ingeniero_reportes', 'ir@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"r": role, "h": hash_password("x-123456")},
        )
        s.commit()
    return token_for("ingeniero_reportes")


def _history(client, token, network=NETWORK):
    r = client.get("/api/v1/reportes/historial", params={"red_codigo": network}, headers=_auth(token))
    assert r.status_code == 200, r.text
    return r.json()["datos"]


def _mid(db, code=NETWORK):
    return db.execute(text("SELECT id FROM networks WHERE code=:c"), {"c": code}).scalar()


class TestWeeklyReport:
    def test_no_data_reports_null_and_not_zero(self, client, admin_token, db, isolated_reports):
        mid = _mid(db)
        found_count = db.execute(
            text("""
            SELECT (SELECT COUNT(*) FROM water_balance WHERE network_id=:m AND timestamp > NOW() - INTERVAL '8 days')
                 + (SELECT COUNT(*) FROM quality_results WHERE network_id=:m AND timestamp > NOW() - INTERVAL '8 days')
        """),
            {"m": mid},
        ).scalar()
        if found_count:
            pytest.skip("La red de prueba ya tiene datos en el periodo")
        out = report_tasks.generate_weekly_pdf(NETWORK)
        assert out["estado"] == "exitoso"
        rep = next(r for r in _history(client, admin_token) if r["id"] == out["reporte_id"])
        assert rep["indicadores"]["ianc_pct"] is None, "Sin balance no hay IANC (antes salía 0,0 %)"
        assert rep["indicadores"]["cloro_residual_mg_l"] is None
        assert rep["estado"] == "bloqueado" and rep["sha256"] == out["sha256"]
        assert rep["red"] and rep["red_codigo"] == NETWORK

    def test_indicators_with_actual_records(self, client, admin_token, db, isolated_reports):
        mid = _mid(db)
        node = db.execute(text("SELECT id FROM nodes WHERE network_id=:m ORDER BY id LIMIT 1"), {"m": mid}).scalar()
        if node is None:
            pytest.skip("La red de prueba no tiene nodos importados")
        yesterday = datetime.now(UTC) - timedelta(days=1)
        for v in (20.0, 30.0):
            isolated_reports["balance"].append(
                db.execute(
                    text("""
                INSERT INTO water_balance (network_id, timestamp, nrw_pct) VALUES (:m, :t, :v) RETURNING id
            """),
                    {"m": mid, "t": yesterday, "v": v},
                ).scalar()
            )
        for v, ok in ((0.4, True), (0.1, False)):
            isolated_reports["calidad"].append(
                db.execute(
                    text("""
                INSERT INTO quality_results (network_id, node_id, timestamp, residual_chlorine, is_compliant)
                VALUES (:m, :n, :t, :v, :ok) RETURNING id
            """),
                    {"m": mid, "n": node, "t": yesterday, "v": v, "ok": ok},
                ).scalar()
            )
        db.commit()
        out = report_tasks.generate_weekly_pdf(NETWORK)
        rep = next(r for r in _history(client, admin_token) if r["id"] == out["reporte_id"])
        nrw, cl = rep["indicadores"]["ianc_pct"], rep["indicadores"]["cloro_residual_mg_l"]
        assert nrw["registros"] >= 2 and nrw["minimo"] <= 20.0 and nrw["maximo"] >= 30.0
        assert cl["registros"] >= 2 and cl["registros_no_cumplen"] >= 1

    def test_download_verifies_integrity(self, client, admin_token, isolated_reports):
        out = report_tasks.generate_weekly_pdf(NETWORK)
        r = client.get(f"/api/v1/reportes/descargar/{out['reporte_id']}", headers=_auth(admin_token))
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        assert r.content[:5] == b"%PDF-"
        assert hashlib.sha256(r.content).hexdigest() == r.headers["x-content-sha256"] == out["sha256"]
        assert NETWORK in r.headers["content-disposition"]

        # A file altered after being locked is not delivered
        path = next((Path(os.environ["ALMACEN_DIR"]) / "reportes").glob(f"reporte_{NETWORK}_*.pdf"))
        path.write_bytes(path.read_bytes() + b"%alterado")
        assert (
            client.get(f"/api/v1/reportes/descargar/{out['reporte_id']}", headers=_auth(admin_token)).status_code == 409
        )

    def test_path_outside_the_directory_403(self, client, admin_token, db, isolated_reports):
        out = report_tasks.generate_weekly_pdf(NETWORK)
        db.execute(text("ALTER TABLE generated_reports DISABLE TRIGGER trigger_generated_reports_immutable"))
        db.execute(text("UPDATE generated_reports SET file_path='/etc/passwd' WHERE id=:i"), {"i": out["reporte_id"]})
        db.execute(text("ALTER TABLE generated_reports ENABLE TRIGGER trigger_generated_reports_immutable"))
        db.commit()
        assert (
            client.get(f"/api/v1/reportes/descargar/{out['reporte_id']}", headers=_auth(admin_token)).status_code == 403
        )

    def test_locked_reports_are_immutable(self, db, isolated_reports):
        out = report_tasks.generate_weekly_pdf(NETWORK)
        with pytest.raises(Exception, match="inmutable"):
            db.execute(text("UPDATE generated_reports SET file_path='x' WHERE id=:i"), {"i": out["reporte_id"]})
        db.rollback()


class TestReportEndpoints:
    def test_unknown_network_404(self, client, admin_token):
        r = client.post("/api/v1/reportes/semanal", params={"red_codigo": "no_existe"}, headers=_auth(admin_token))
        assert r.status_code == 404 and "Red" in r.json()["detail"]

    def test_engineer_queries_and_generates(self, client, engineer_token, monkeypatch, db, isolated_reports):
        from types import SimpleNamespace

        from core.celery_app import celery_app

        sent_items = []
        monkeypatch.setattr(
            celery_app,
            "send_task",
            lambda name, args=None, **kw: sent_items.append((name, args)) or SimpleNamespace(id="t-rep-test"),
        )
        assert client.get("/api/v1/reportes/historial", headers=_auth(engineer_token)).status_code == 200
        r = client.post("/api/v1/reportes/semanal", params={"red_codigo": NETWORK}, headers=_auth(engineer_token))
        assert r.status_code == 202
        # F3: the API generates the task_id and records the task BEFORE sending it
        task_id = r.json()["task_id"]
        assert sent_items == [("api.tasks.report_tasks.generate_weekly_pdf", [NETWORK])]
        row = db.execute(
            text(
                "SELECT status AS estado, task_type AS tipo_tarea, time_limit_s AS limite_s FROM async_tasks WHERE id = :t"
            ),
            {"t": task_id},
        ).fetchone()
        assert row is not None and row[0] == "PENDIENTE" and row[1] == "reporte_pdf" and row[2] > 0
        db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": task_id})
        db.commit()

    def test_crew_has_no_access(self, client, operator_token):
        assert client.get("/api/v1/reportes/historial", headers=_auth(operator_token)).status_code == 403
        assert (
            client.post(
                "/api/v1/reportes/semanal", params={"red_codigo": NETWORK}, headers=_auth(operator_token)
            ).status_code
            == 403
        )

    def test_unknown_download_404(self, client, admin_token):
        assert client.get("/api/v1/reportes/descargar/999999999", headers=_auth(admin_token)).status_code == 404
