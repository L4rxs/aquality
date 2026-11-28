"""
Semana 1 — R4/R5: errores visibles en Celery, export-inp por código y colas
WNTR separadas (interactiva vs batch).
"""

import hashlib

import pytest
from sqlalchemy import text

from api.tasks.simulation_tasks import simulate_municipio_task
from core.celery_app import QUEUE_SIM_BATCH, QUEUE_SIM_INTERACTIVA, celery_app
from epanet.simulator import SimulationError, get_default_inp_path


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


class TestExportInpPorCodigo:
    @pytest.fixture
    def cerete_con_tilde(self, db):
        row = db.execute(text("SELECT id, nombre FROM municipios WHERE codigo='cerete'")).fetchone()
        db.execute(text("UPDATE municipios SET nombre = 'Cereté' WHERE id = :i"), {"i": row[0]})
        db.commit()
        yield row[0]
        db.execute(text("UPDATE municipios SET nombre = :n WHERE id = :i"), {"n": row[1], "i": row[0]})
        db.commit()

    def test_export_cerete_con_tilde_resuelve_por_codigo(self, client, admin_token, cerete_con_tilde):
        res = client.get(f"/api/v1/red/{cerete_con_tilde}/export-inp", headers=_auth(admin_token))
        assert res.status_code == 200, res.text
        esperado = hashlib.sha256(get_default_inp_path("cerete").read_bytes()).hexdigest()
        assert res.headers["X-Content-SHA256"] == esperado

    def test_export_municipio_inexistente_404(self, client, admin_token):
        res = client.get("/api/v1/red/999999/export-inp", headers=_auth(admin_token))
        assert res.status_code == 404


class TestCeleryRegistraFallos:
    @pytest.fixture
    def municipio_sin_inp(self, db):
        mid = db.execute(
            text("""
            INSERT INTO municipios (codigo, nombre, activo)
            VALUES ('test_sin_inp_semana1', 'Test sin INP', FALSE)
            ON CONFLICT (codigo) DO UPDATE SET activo = FALSE
            RETURNING id
        """)
        ).scalar()
        db.commit()
        yield mid
        db.execute(text("DELETE FROM municipios WHERE id = :i"), {"i": mid})
        db.commit()

    def test_simulacion_fallida_queda_failure_no_success(self, municipio_sin_inp):
        res = simulate_municipio_task.apply(args=[municipio_sin_inp])
        assert res.failed(), f"La tarea reportó {res.state} pese a fallar"
        assert isinstance(res.result, SimulationError)

    def test_municipio_inexistente_falla_sin_reintentar(self):
        res = simulate_municipio_task.apply(args=[999999])
        assert res.failed()
        assert isinstance(res.result, ValueError)


class TestColasSeparadas:
    @pytest.mark.parametrize(
        "task_name,cola",
        [
            ("tasks.simulation_tasks.simulate_municipio_task", QUEUE_SIM_BATCH),
            ("tasks.simulation_tasks.simulate_all_municipios_task", QUEUE_SIM_BATCH),
            ("api.tasks.quality_tasks.simular_calidad_agua", QUEUE_SIM_BATCH),
            ("api.tasks.scenarios.run_scenario_simulation", QUEUE_SIM_INTERACTIVA),
            ("api.tasks.calibration.run_calibration_pipeline", QUEUE_SIM_INTERACTIVA),
            ("api.tasks.scada_tasks.simular_antes_de_operar", QUEUE_SIM_INTERACTIVA),
            ("api.tasks.redes_tasks.run_red_upload_pipeline", QUEUE_SIM_INTERACTIVA),
        ],
    )
    def test_enrutamiento(self, task_name, cola):
        route = celery_app.amqp.router.route({}, task_name)
        assert route["queue"].name == cola

    def test_beat_wntr_va_a_batch(self):
        sched = celery_app.conf.beat_schedule
        for clave in ("simulate-every-hour", "calidad-agua"):
            ruta = celery_app.amqp.router.route({}, sched[clave]["task"])
            assert ruta["queue"].name == QUEUE_SIM_BATCH, clave

    def test_ninguna_tarea_periodica_usa_la_cola_interactiva(self):
        for nombre, cfg in celery_app.conf.beat_schedule.items():
            ruta = celery_app.amqp.router.route({}, cfg["task"])
            assert ruta["queue"].name != QUEUE_SIM_INTERACTIVA, nombre
