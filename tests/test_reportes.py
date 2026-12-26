"""
Semana 4 — Reporte regulatorio semanal (IANC + calidad) y vista /reportes.

Cubre: indicadores solo con registros reales (sin datos → null, nunca 0),
historial con SHA-256 e indicadores, descarga con verificación de
integridad y de ruta, y control de roles (ingeniero sí, cuadrilla no).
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
from tests.auth_util import token_para

RED = "san_carlos"


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture
def reportes_aislados(tmp_path, monkeypatch, db):
    """REPORTES_DIR temporal; al final se borran los reportes y datos creados."""
    monkeypatch.setenv("REPORTES_DIR", str(tmp_path / "reportes"))
    from tests.conftest import almacen_temporal

    pila = ExitStack()
    pila.enter_context(almacen_temporal(tmp_path, monkeypatch))  # F11: PDF en el almacén temporal
    antes = {r[0] for r in db.execute(text("SELECT id FROM generated_reports")).fetchall()}
    creados = {"balance": [], "calidad": []}
    yield creados
    db.rollback()
    nuevos = list({r[0] for r in db.execute(text("SELECT id FROM generated_reports")).fetchall()} - antes)
    if nuevos:
        # Los reportes 'bloqueado' son inmutables por trigger: solo la limpieza de tests lo desactiva
        db.execute(text("ALTER TABLE generated_reports DISABLE TRIGGER trigger_generated_reports_immutable"))
        db.execute(text("DELETE FROM generated_reports WHERE id = ANY(:i)"), {"i": nuevos})
        db.execute(text("ALTER TABLE generated_reports ENABLE TRIGGER trigger_generated_reports_immutable"))
    if creados["balance"]:
        db.execute(text("DELETE FROM water_balance WHERE id = ANY(:i)"), {"i": creados["balance"]})
    if creados["calidad"]:
        db.execute(text("DELETE FROM quality_results WHERE id = ANY(:i)"), {"i": creados["calidad"]})
    db.commit()
    pila.close()


@pytest.fixture(scope="module")
def ingeniero_token():
    from api.core.database import SessionLocal

    with SessionLocal() as s:
        rol = s.execute(text("SELECT id FROM roles WHERE name='ingeniero'")).scalar()
        s.execute(
            text("""
            INSERT INTO users (role_id, username, email, hashed_password, is_active)
            VALUES (:r, 'ingeniero_reportes', 'ir@test.local', :h, TRUE)
            ON CONFLICT (username) DO UPDATE SET role_id = EXCLUDED.role_id, is_active = TRUE
        """),
            {"r": rol, "h": hash_password("x-123456")},
        )
        s.commit()
    return token_para("ingeniero_reportes")


def _historial(client, token, red=RED):
    r = client.get("/api/v1/reportes/historial", params={"red_codigo": red}, headers=_auth(token))
    assert r.status_code == 200, r.text
    return r.json()["datos"]


def _mid(db, codigo=RED):
    return db.execute(text("SELECT id FROM networks WHERE code=:c"), {"c": codigo}).scalar()


class TestReporteSemanal:
    def test_sin_datos_reporta_null_y_no_cero(self, client, admin_token, db, reportes_aislados):
        mid = _mid(db)
        hay = db.execute(
            text("""
            SELECT (SELECT COUNT(*) FROM water_balance WHERE network_id=:m AND timestamp > NOW() - INTERVAL '8 days')
                 + (SELECT COUNT(*) FROM quality_results WHERE network_id=:m AND timestamp > NOW() - INTERVAL '8 days')
        """),
            {"m": mid},
        ).scalar()
        if hay:
            pytest.skip("La red de prueba ya tiene datos en el periodo")
        out = report_tasks.generar_pdf_semanal(RED)
        assert out["estado"] == "exitoso"
        rep = next(r for r in _historial(client, admin_token) if r["id"] == out["reporte_id"])
        assert rep["indicadores"]["ianc_pct"] is None, "Sin balance no hay IANC (antes salía 0,0 %)"
        assert rep["indicadores"]["cloro_residual_mg_l"] is None
        assert rep["estado"] == "bloqueado" and rep["sha256"] == out["sha256"]
        assert rep["red"] and rep["red_codigo"] == RED

    def test_indicadores_con_registros_reales(self, client, admin_token, db, reportes_aislados):
        mid = _mid(db)
        nodo = db.execute(text("SELECT id FROM nodes WHERE network_id=:m ORDER BY id LIMIT 1"), {"m": mid}).scalar()
        if nodo is None:
            pytest.skip("La red de prueba no tiene nodos importados")
        ayer = datetime.now(UTC) - timedelta(days=1)
        for v in (20.0, 30.0):
            reportes_aislados["balance"].append(
                db.execute(
                    text("""
                INSERT INTO water_balance (network_id, timestamp, nrw_pct) VALUES (:m, :t, :v) RETURNING id
            """),
                    {"m": mid, "t": ayer, "v": v},
                ).scalar()
            )
        for v, ok in ((0.4, True), (0.1, False)):
            reportes_aislados["calidad"].append(
                db.execute(
                    text("""
                INSERT INTO quality_results (network_id, node_id, timestamp, residual_chlorine, is_compliant)
                VALUES (:m, :n, :t, :v, :ok) RETURNING id
            """),
                    {"m": mid, "n": nodo, "t": ayer, "v": v, "ok": ok},
                ).scalar()
            )
        db.commit()
        out = report_tasks.generar_pdf_semanal(RED)
        rep = next(r for r in _historial(client, admin_token) if r["id"] == out["reporte_id"])
        ianc, cl = rep["indicadores"]["ianc_pct"], rep["indicadores"]["cloro_residual_mg_l"]
        assert ianc["registros"] >= 2 and ianc["minimo"] <= 20.0 and ianc["maximo"] >= 30.0
        assert cl["registros"] >= 2 and cl["registros_no_cumplen"] >= 1

    def test_descarga_verifica_integridad(self, client, admin_token, reportes_aislados):
        out = report_tasks.generar_pdf_semanal(RED)
        r = client.get(f"/api/v1/reportes/descargar/{out['reporte_id']}", headers=_auth(admin_token))
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        assert r.content[:5] == b"%PDF-"
        assert hashlib.sha256(r.content).hexdigest() == r.headers["x-content-sha256"] == out["sha256"]
        assert RED in r.headers["content-disposition"]

        # Un archivo alterado después de bloqueado no se entrega
        ruta = next((Path(os.environ["ALMACEN_DIR"]) / "reportes").glob(f"reporte_{RED}_*.pdf"))
        ruta.write_bytes(ruta.read_bytes() + b"%alterado")
        assert (
            client.get(f"/api/v1/reportes/descargar/{out['reporte_id']}", headers=_auth(admin_token)).status_code == 409
        )

    def test_ruta_fuera_del_directorio_403(self, client, admin_token, db, reportes_aislados):
        out = report_tasks.generar_pdf_semanal(RED)
        db.execute(text("ALTER TABLE generated_reports DISABLE TRIGGER trigger_generated_reports_immutable"))
        db.execute(text("UPDATE generated_reports SET file_path='/etc/passwd' WHERE id=:i"), {"i": out["reporte_id"]})
        db.execute(text("ALTER TABLE generated_reports ENABLE TRIGGER trigger_generated_reports_immutable"))
        db.commit()
        assert (
            client.get(f"/api/v1/reportes/descargar/{out['reporte_id']}", headers=_auth(admin_token)).status_code == 403
        )

    def test_reportes_bloqueados_son_inmutables(self, db, reportes_aislados):
        out = report_tasks.generar_pdf_semanal(RED)
        with pytest.raises(Exception, match="inmutable"):
            db.execute(text("UPDATE generated_reports SET file_path='x' WHERE id=:i"), {"i": out["reporte_id"]})
        db.rollback()


class TestEndpointsReportes:
    def test_red_inexistente_404(self, client, admin_token):
        r = client.post("/api/v1/reportes/semanal", params={"red_codigo": "no_existe"}, headers=_auth(admin_token))
        assert r.status_code == 404 and "Red" in r.json()["detail"]

    def test_ingeniero_consulta_y_genera(self, client, ingeniero_token, monkeypatch, db, reportes_aislados):
        from types import SimpleNamespace

        from core.celery_app import celery_app

        enviados = []
        monkeypatch.setattr(
            celery_app,
            "send_task",
            lambda name, args=None, **kw: enviados.append((name, args)) or SimpleNamespace(id="t-rep-test"),
        )
        assert client.get("/api/v1/reportes/historial", headers=_auth(ingeniero_token)).status_code == 200
        r = client.post("/api/v1/reportes/semanal", params={"red_codigo": RED}, headers=_auth(ingeniero_token))
        assert r.status_code == 202
        # F3: la API genera el task_id y registra la tarea ANTES de enviarla
        task_id = r.json()["task_id"]
        assert enviados == [("api.tasks.report_tasks.generar_pdf_semanal", [RED])]
        fila = db.execute(
            text(
                "SELECT status AS estado, task_type AS tipo_tarea, time_limit_s AS limite_s FROM async_tasks WHERE id = :t"
            ),
            {"t": task_id},
        ).fetchone()
        assert fila is not None and fila[0] == "PENDIENTE" and fila[1] == "reporte_pdf" and fila[2] > 0
        db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": task_id})
        db.commit()

    def test_cuadrilla_no_accede(self, client, operador_token):
        assert client.get("/api/v1/reportes/historial", headers=_auth(operador_token)).status_code == 403
        assert (
            client.post(
                "/api/v1/reportes/semanal", params={"red_codigo": RED}, headers=_auth(operador_token)
            ).status_code
            == 403
        )

    def test_descarga_inexistente_404(self, client, admin_token):
        assert client.get("/api/v1/reportes/descargar/999999999", headers=_auth(admin_token)).status_code == 404
