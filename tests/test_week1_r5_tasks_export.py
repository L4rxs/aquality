"""Week 1 — R4/R5: visible errors in Celery, export-inp by code and separate WNTR queues (interactive vs batch)."""

import hashlib

import pytest
from sqlalchemy import text

from api.tasks.simulation_tasks import simulate_network_task
from core.celery_app import QUEUE_SIM_BATCH, QUEUE_SIM_INTERACTIVE, celery_app
from epanet.simulator import SimulationError, get_default_inp_path


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


class TestExportInpByCode:
    @pytest.fixture
    def cerete_with_accent(self, db):
        row = db.execute(text("SELECT id, name FROM networks WHERE code='cerete'")).fetchone()
        db.execute(text("UPDATE networks SET name = 'Cereté' WHERE id = :i"), {"i": row[0]})
        db.commit()
        yield row[0]
        db.execute(text("UPDATE networks SET name = :n WHERE id = :i"), {"n": row[1], "i": row[0]})
        db.commit()

    def test_export_cerete_with_accent_resolves_by_code(self, client, admin_token, cerete_with_accent):
        res = client.get(f"/api/v1/network-elements/{cerete_with_accent}/export-inp", headers=_auth(admin_token))
        assert res.status_code == 200, res.text
        expected = hashlib.sha256(get_default_inp_path("cerete").read_bytes()).hexdigest()
        assert res.headers["X-Content-SHA256"] == expected

    def test_export_unknown_network_404(self, client, admin_token):
        res = client.get("/api/v1/network-elements/999999/export-inp", headers=_auth(admin_token))
        assert res.status_code == 404


class TestCeleryRecordsFailures:
    @pytest.fixture
    def network_without_inp(self, db):
        mid = db.execute(
            text("""
            INSERT INTO networks (code, name, is_active)
            VALUES ('test_sin_inp_semana1', 'Test sin INP', FALSE)
            ON CONFLICT (code) DO UPDATE SET is_active = FALSE
            RETURNING id
        """)
        ).scalar()
        db.commit()
        yield mid
        db.execute(text("DELETE FROM networks WHERE id = :i"), {"i": mid})
        db.commit()

    def test_failed_simulation_ends_as_failure_not_success(self, network_without_inp):
        res = simulate_network_task.apply(args=[network_without_inp])
        assert res.failed(), f"La tarea reportó {res.state} pese a fallar"
        assert isinstance(res.result, SimulationError)

    def test_unknown_network_fails_without_retrying(self):
        res = simulate_network_task.apply(args=[999999])
        assert res.failed()
        assert isinstance(res.result, ValueError)


class TestSeparateQueues:
    @pytest.mark.parametrize(
        "task_name,queue",
        [
            ("tasks.simulation_tasks.simulate_network_task", QUEUE_SIM_BATCH),
            ("tasks.simulation_tasks.simulate_all_networks_task", QUEUE_SIM_BATCH),
            ("api.tasks.quality_tasks.simulate_water_quality", QUEUE_SIM_BATCH),
            ("api.tasks.scenarios.run_scenario_simulation", QUEUE_SIM_INTERACTIVE),
            ("api.tasks.calibration.run_calibration_pipeline", QUEUE_SIM_INTERACTIVE),
            ("api.tasks.scada_tasks.simulate_before_operating", QUEUE_SIM_INTERACTIVE),
            ("api.tasks.network_tasks.run_network_upload_pipeline", QUEUE_SIM_INTERACTIVE),
        ],
    )
    def test_routing(self, task_name, queue):
        route = celery_app.amqp.router.route({}, task_name)
        assert route["queue"].name == queue

    def test_beat_wntr_goes_to_batch(self):
        sched = celery_app.conf.beat_schedule
        for key in ("simulate-every-hour", "water-quality"):
            path = celery_app.amqp.router.route({}, sched[key]["task"])
            assert path["queue"].name == QUEUE_SIM_BATCH, key

    def test_no_periodic_task_uses_the_interactive_queue(self):
        for name, cfg in celery_app.conf.beat_schedule.items():
            path = celery_app.amqp.router.route({}, cfg["task"])
            assert path["queue"].name != QUEUE_SIM_INTERACTIVE, name
