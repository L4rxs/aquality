"""
F3 — Robust Celery.

Covers: late acks and redelivery if the worker dies, time limits per task, `task_routes` as
the only source of the queues, the TrackedTask base (status, attempts, idempotency, explicit
abandonment), the periodic cleanup of stuck records and the "Hecho cuando" test: a real
worker that dies in the middle of an audit.
"""

import os
import re
import signal
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent))

from api.tasks.maintenance_tasks import clean  # noqa: E402
from core import tracked_task  # noqa: E402
from core.celery_app import LIMITS, TASK_ROUTES, celery_app, task_limit  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "epanet" / "ejemplos" / "proyecto_nuevo_epsg9377.inp"
AUDIT = "api.tasks.audit_tasks.run_audit_task"


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _recorded_tasks():
    celery_app.loader.import_default_modules()
    return {n: t for n, t in celery_app.tasks.items() if not n.startswith(("celery.", "tests."))}


def _queue(name):
    return celery_app.amqp.router.route({}, name)["queue"].name


# ───────────────────────────── Configuration ─────────────────────────────


class TestConfiguration:
    def test_late_acks_and_redelivery_if_the_worker_dies(self):
        conf = celery_app.conf
        assert conf.task_acks_late is True
        assert conf.task_reject_on_worker_lost is True
        assert conf.result_expires and conf.result_expires > 0

    def test_redis_visibility_exceeds_the_cleanup(self):
        """Redis redelivers after the cleanup has already marked the error (2× the limit)."""
        vis = celery_app.conf.broker_transport_options["visibility_timeout"]
        assert vis > 2 * max(hard for _, hard in LIMITS.values())

    def test_each_task_has_its_own_route_and_limit(self):
        for name, task in _recorded_tasks().items():
            assert name in LIMITS, f"{name} sin límite propio en LIMITS"
            soft, hard = LIMITS[name]
            assert 0 < soft < hard, name
            assert (task.soft_time_limit, task.time_limit) == (soft, hard), name
            assert _queue(name) != "celery", f"{name} sin ruta en task_routes"

    def test_all_inherit_from_tracked_task(self):
        for name, task in _recorded_tasks().items():
            assert isinstance(task, tracked_task.TrackedTask), name

    def test_stumpy_and_nhits_go_to_the_ml_queue(self):
        """The decorator used to say `general` and the beat `ml`: it went to one or the other depending on who sent it."""
        for name in ("api.tasks.ai_tasks.detect_stumpy_anomalies", "api.tasks.ai_tasks.train_nhits"):
            assert _queue(name) == "ml"
            assert getattr(celery_app.tasks[name], "queue", None) is None

    def test_manual_simulation_goes_to_the_interactive_queue(self):
        assert _queue("tasks.simulation_tasks.simulate_network_interactive") == "simulation_interactive"
        assert _queue("tasks.simulation_tasks.simulate_network_task") == "simulation_batch"

    def test_nobody_sets_the_queue_outside_task_routes(self):
        """`queue=` can only appear in core/celery_app.py (task_routes)."""
        culprits = []
        for path in (ROOT / "src").rglob("*.py"):
            if path.name == "celery_app.py" and path.parent.name == "core":
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"\bqueue\s*=", line) and not line.lstrip().startswith("#"):
                    culprits.append(f"{path.relative_to(ROOT)}:{n}")
        assert not culprits, culprits

    def test_beat_without_queue_and_with_cleanup(self):
        sched = celery_app.conf.beat_schedule
        assert "clean-stuck-tasks" in sched
        for key, cfg in sched.items():
            assert "queue" not in cfg.get("options", {}), key

    @staticmethod
    def _queues_by_worker(compose_file: str) -> dict[str, set[str]]:
        """Queues each worker of a Compose file consumes (``--queues=``; the production ML worker has them in its image)."""
        services = yaml.safe_load((ROOT / compose_file).read_text(encoding="utf-8"))["services"]
        found: dict[str, set[str]] = {}
        for name, service in services.items():
            command = service.get("command") or ""
            command = command if isinstance(command, str) else " ".join(command)
            m = re.search(r"--queues=(\S+)", command)
            if m:
                found[name] = set(m.group(1).split(","))
            elif name == "worker-ml":
                image = re.search(r'"--queues=([^"]+)"', (ROOT / "Dockerfile.prod").read_text(encoding="utf-8"))
                assert image, "La imagen de worker-ml no declara sus colas"
                found[name] = set(image.group(1).split(","))
            else:
                assert not re.search(r"celery .*\bworker\b", command), f"{compose_file}: {name} sin --queues"
        return found

    @pytest.mark.parametrize("compose_file", ["docker-compose.yml", "docker-compose.prod.yml"])
    def test_every_queue_has_a_worker(self, compose_file):
        """E0i3: a queue with no consumer leaves its tasks waiting forever."""
        workers = self._queues_by_worker(compose_file)
        consumed = set().union(*workers.values())
        # ``celery`` receives the tasks that are not in task_routes
        required = {route["queue"] for route in TASK_ROUTES.values()} | {celery_app.conf.task_default_queue}
        assert required <= consumed, f"{compose_file}: colas sin worker {required - consumed}"
        # An old or misspelt name in ``--queues`` does not pass either (``simulation``: queue of the plan, no tasks
        # yet)
        assert consumed <= required | {"simulation"}, f"{compose_file}: colas que nadie usa {consumed - required}"

    def test_simulation_workers_with_a_memory_limit(self):
        svc = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        for name in ("worker-sim", "worker-sim-interactivo", "worker-auditoria"):
            assert "--max-memory-per-child" in svc[name]["command"], name

    def test_workers_recycle_the_child_process(self):
        """F27b: the workers kept memory between tasks; they are recycled by tasks and by memory."""
        svc = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        for name in ("worker-general", "worker-sim", "worker-sim-interactivo", "worker-auditoria"):
            cmd = svc[name]["command"]
            assert "--max-tasks-per-child=${CELERY_MAX_TAREAS_HIJO:-20}" in cmd, name
            assert "--max-memory-per-child=${CELERY_MAX_MEMORIA_HIJO_KB:-800000}" in cmd, name

    def test_flower_with_credentials_and_only_on_localhost(self):
        svc = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        flower = svc["flower"]
        assert flower["profiles"] == ["monitoreo"]
        assert all(str(p).startswith("127.0.0.1:") for p in flower["ports"])
        assert "FLOWER_BASIC_AUTH" in " ".join(flower["command"])


# ───────────────────────────── TareaRastreada ─────────────────────────────

_CALLS = []


@celery_app.task(name="tests.f03.eco", bind=True)
def _echo(self, value, fail=False):
    _CALLS.append(value)
    if fail:
        raise RuntimeError("fallo provocado")
    return value


@pytest.fixture
def recorded_task(db):
    tid = f"f03-{uuid.uuid4()}"
    tracked_task.register(db, tid, "tests.f03.eco", "prueba", 0, None)
    db.commit()
    _CALLS.clear()
    yield tid
    db.rollback()
    db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
    db.commit()


def _row(db, tid):
    db.rollback()  # see what another connection committed
    return (
        db.execute(
            text("""
            SELECT status AS estado, attempts AS intentos, result AS resultado, error, started_at AS iniciado_en,
                   created_at AS creado_en, updated_at AS actualizado_en, reference_id AS referencia_id
              FROM async_tasks WHERE id = :t
        """),
            {"t": tid},
        )
        .mappings()
        .first()
    )


class TestTrackedTask:
    def test_records_start_attempts_and_result(self, db, recorded_task):
        res = _echo.apply(args=[{"ok": 1}], task_id=recorded_task)
        assert res.successful()
        row = _row(db, recorded_task)
        assert row["estado"] == "COMPLETED" and row["intentos"] == 1
        assert row["resultado"] == {"ok": 1} and row["iniciado_en"] is not None

    def test_the_end_is_recorded_before_saving_the_result(self, db, recorded_task):
        """
        Without going through Celery's tracer (neither on_success nor the backend): if the process
        dies right after storing SUCCESS, the record is already COMPLETED. In the deployment,
        "succeeded before the worker was lost" was seen with the record in IN_PROGRESS when this was
        done in on_success.
        """
        _echo.push_request(id=recorded_task, retries=0)
        try:
            assert _echo("directo") == "directo"
        finally:
            _echo.pop_request()
        row = _row(db, recorded_task)
        assert row["estado"] == "COMPLETED" and row["resultado"] == "directo"

    def test_repeated_task_id_neither_duplicates_nor_repeats(self, db, recorded_task):
        tracked_task.register(db, recorded_task, "tests.f03.eco", "prueba", 0, None)
        db.commit()
        assert db.execute(text("SELECT COUNT(*) FROM async_tasks WHERE id = :t"), {"t": recorded_task}).scalar() == 1
        _echo.apply(args=["a"], task_id=recorded_task)
        second = _echo.apply(args=["a"], task_id=recorded_task)
        assert second.result == "a"
        assert _CALLS == ["a"], "una reentrega de una tarea ya completada no debe repetir el trabajo"

    def test_exception_ends_up_failed_with_the_reason(self, db, recorded_task):
        res = _echo.apply(args=["x"], kwargs={"fail": True}, task_id=recorded_task)
        assert res.failed()
        row = _row(db, recorded_task)
        assert row["estado"] == "FAILED" and "fallo provocado" in row["error"]

    def test_result_with_error_status_ends_up_failed(self, db, recorded_task):
        _echo.apply(args=[{"estado": "error", "mensaje": "CSV sin filas válidas"}], task_id=recorded_task)
        row = _row(db, recorded_task)
        assert row["estado"] == "FAILED" and row["error"] == "CSV sin filas válidas"

    def test_too_many_redeliveries_are_abandoned_explicitly(self, db, recorded_task):
        from api.core.sessions import redis_client

        cli = redis_client()
        key = f"aq:celery:ejecuciones:{recorded_task}:0"
        cli.set(key, 1 + tracked_task.max_redeliveries())  # the worker died in every previous attempt
        try:
            res = _echo.apply(args=["no-corre"], task_id=recorded_task)
        finally:
            cli.delete(key)
        assert res.failed() and isinstance(res.result, tracked_task.AbandonedTask)
        assert _CALLS == []
        row = _row(db, recorded_task)
        assert row["estado"] == "FAILED" and "abandonada" in row["error"].lower()

    def test_failure_turns_the_domain_record_to_error(self, db, recorded_task, project):
        run_id = _run(db, project, recorded_task, "ejecutando")
        _echo.apply(args=["x"], kwargs={"fail": True}, task_id=recorded_task)
        db.rollback()
        run = db.execute(text("SELECT status AS estado, error FROM audit_runs WHERE id = :r"), {"r": run_id}).fetchone()
        assert run[0] == "error" and "fallo provocado" in run[1]

    def test_enqueue_records_before_sending(self, db, monkeypatch):
        seen = []

        def send_task(name, args=None, kwargs=None, task_id=None, **opts):
            row = db.execute(
                text("SELECT status AS estado, time_limit_s AS limite_s FROM async_tasks WHERE id = :t"), {"t": task_id}
            ).fetchone()
            seen.append((name, task_id, row, opts))
            return SimpleNamespace(id=task_id)

        monkeypatch.setattr(celery_app, "send_task", send_task)
        tid = tracked_task.enqueue(
            db,
            "api.tasks.report_tasks.generate_weekly_pdf",
            kind="reporte_pdf",
            reference_id=0,
            network_id=None,
            args=["x"],
        )
        try:
            (name, sent, row, opts) = seen[0]
            assert sent == tid and row[0] == "PENDIENTE"
            assert row[1] == task_limit("api.tasks.report_tasks.generate_weekly_pdf")
            assert "queue" not in opts, "la cola la decide task_routes"
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_broker_down_leaves_the_record_as_failed(self, db, monkeypatch):
        def send_task(*a, **k):
            raise ConnectionError("broker caído")

        monkeypatch.setattr(celery_app, "send_task", send_task)
        tid = str(uuid.uuid4())
        with pytest.raises(ConnectionError):
            tracked_task.enqueue(db, "tests.f03.eco", kind="prueba", reference_id=0, network_id=None, task_id=tid)
        try:
            row = _row(db, tid)
            assert row["estado"] == "FAILED" and "broker caído" in row["error"]
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()


# ───────────────────────────── Periodic cleanup ───────────────────────────────


@pytest.fixture
def project(db):
    pid = db.execute(
        text("""
        INSERT INTO audit_projects (name, type, design_population, file_name, file_sha256,
                                    file_path, source_crs, detected_crs, diagnosis, network_geojson,
                                    status)
        VALUES ('F3 prueba', 'diseno_nuevo', 1000, 'p.inp', repeat('0', 64), '', 'EPSG:9377', TRUE,
                CAST('{}' AS jsonb), CAST('{}' AS jsonb), 'auditando')
        RETURNING id
    """)
    ).scalar()
    db.commit()
    yield pid
    db.rollback()
    db.execute(text("DELETE FROM audit_projects WHERE id = :p"), {"p": pid})
    db.commit()


def _run(db, pid, tid, status):
    run_id = db.execute(
        text("""
        INSERT INTO audit_runs (project_id, status, task_id) VALUES (:p, :e, :t) RETURNING id
    """),
        {"p": pid, "e": status, "t": tid},
    ).scalar()
    db.commit()
    return run_id


@pytest.fixture
def foreign_rows(db):
    """
    Open rows that the test does NOT create (like those of another user in a database with real
    work), old enough for any clock to reach them. The cleanup tests must only touch their own rows
    (``scope``): at the end, these are still open.
    """
    tid = f"ajena-{uuid.uuid4()}"
    mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
    pid = db.execute(
        text("""
        INSERT INTO audit_projects (name, type, design_population, file_name, file_sha256,
                                    file_path, source_crs, detected_crs, diagnosis, network_geojson,
                                    status)
        VALUES ('F7 fila ajena', 'diseno_nuevo', 1000, 'p.inp', repeat('0', 64), '', 'EPSG:9377', TRUE,
                CAST('{}' AS jsonb), CAST('{}' AS jsonb), 'auditando')
        RETURNING id
    """)
    ).scalar()
    run_id = db.execute(
        text("""
        INSERT INTO audit_runs (project_id, status, task_id, started_at)
        VALUES (:p, 'ejecutando', :t, NOW() - INTERVAL '30 days') RETURNING id
    """),
        {"p": pid, "t": tid},
    ).scalar()
    tracked_task.register(db, tid, AUDIT, "auditoria", run_id, None)
    db.execute(
        text("""
        UPDATE async_tasks SET status = 'IN_PROGRESS', created_at = NOW() - INTERVAL '30 days',
               started_at = NOW() - INTERVAL '30 days'
         WHERE id = :t
    """),
        {"t": tid},
    )
    cid = db.execute(
        text("""
        INSERT INTO calibrations (network_id, period_month, period_year, status, task_id, created_at)
        VALUES (:m, 2, 2026, 'ejecutando', :t, NOW() - INTERVAL '30 days') RETURNING id
    """),
        {"m": mid, "t": f"ajena-{uuid.uuid4()}"},
    ).scalar()
    db.commit()
    foreign_rows = SimpleNamespace(tid=tid, project=pid, run_id=run_id, calibration=cid)
    yield foreign_rows
    db.rollback()
    try:
        assert _foreign_statuses(db, foreign_rows) == ("IN_PROGRESS", "ejecutando", "auditando", "ejecutando"), (
            "la limpieza de un test tocó filas abiertas que no eran suyas"
        )
    finally:
        db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
        db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cid})
        db.execute(text("DELETE FROM audit_projects WHERE id = :p"), {"p": pid})
        db.commit()


def _foreign_statuses(db, a):
    db.rollback()
    return (
        db.execute(text("SELECT status AS estado FROM async_tasks WHERE id = :t"), {"t": a.tid}).scalar(),
        db.execute(text("SELECT status AS estado FROM audit_runs WHERE id = :r"), {"r": a.run_id}).scalar(),
        db.execute(text("SELECT status AS estado FROM audit_projects WHERE id = :p"), {"p": a.project}).scalar(),
        db.execute(text("SELECT status AS estado FROM calibrations WHERE id = :c"), {"c": a.calibration}).scalar(),
    )


@pytest.mark.usefixtures("foreign_rows")
class TestCleanup:
    def test_marks_error_only_after_twice_the_limit(self, db, project):
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, AUDIT, "auditoria", 0, None)
        run_id = _run(db, project, tid, "ejecutando")
        db.execute(text("UPDATE async_tasks SET status='IN_PROGRESS', started_at=NOW() WHERE id=:t"), {"t": tid})
        db.commit()
        now = db.execute(text("SELECT NOW()")).scalar()
        double = 2 * task_limit(AUDIT)
        try:
            my_rows = {"tareas_async": [tid], "auditoria_corridas": [run_id]}
            clean(now=now + timedelta(seconds=double - 60), scope=my_rows)
            assert _row(db, tid)["estado"] == "IN_PROGRESS"

            clean(now=now + timedelta(seconds=double + 5), scope=my_rows)
            row = _row(db, tid)
            assert row["estado"] == "FAILED" and f"{double} s" in row["error"]
            run = db.execute(
                text("SELECT status AS estado, error FROM audit_runs WHERE id=:r"), {"r": run_id}
            ).fetchone()
            assert run[0] == "error" and "Sin respuesta del worker" in run[1]
            assert (
                db.execute(text("SELECT status AS estado FROM audit_projects WHERE id=:p"), {"p": project}).scalar()
                == "error"
            )
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_each_task_uses_its_own_limit(self, db):
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, "api.tasks.scada_tasks.simulate_before_operating", "prueba", 0, None)
        db.commit()
        now = db.execute(text("SELECT NOW()")).scalar()
        try:
            # SCADA: hard limit 180 s
            clean(now=now + timedelta(seconds=2 * 180 + 5), scope={"tareas_async": [tid]})
            assert _row(db, tid)["estado"] == "FAILED"
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_run_without_a_task_record_is_also_cleaned(self, db, project):
        run_id = _run(db, project, None, "pendiente")
        now = db.execute(text("SELECT NOW()")).scalar()
        clean(now=now + timedelta(seconds=2 * task_limit(AUDIT) + 5), scope={"auditoria_corridas": [run_id]})
        db.rollback()
        assert (
            db.execute(text("SELECT status AS estado FROM audit_runs WHERE id=:r"), {"r": run_id}).scalar() == "error"
        )

    def test_stuck_calibration_becomes_an_error(self, db):
        mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
        cid = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status, task_id)
            VALUES (:m, 1, 2026, 'ejecutando', :t) RETURNING id
        """),
            {"m": mid, "t": f"f03-{uuid.uuid4()}"},
        ).scalar()
        db.commit()
        try:
            now = db.execute(text("SELECT NOW()")).scalar()
            clean(now=now + timedelta(seconds=60), scope={"calibraciones": [cid]})
            db.rollback()
            assert (
                db.execute(text("SELECT status AS estado FROM calibrations WHERE id=:c"), {"c": cid}).scalar()
                == "ejecutando"
            )
            clean(
                now=now + timedelta(seconds=2 * task_limit("api.tasks.calibration.run_calibration_pipeline") + 5),
                scope={"calibraciones": [cid]},
            )
            db.rollback()
            assert (
                db.execute(text("SELECT status AS estado FROM calibrations WHERE id=:c"), {"c": cid}).scalar()
                == "error"
            )
        finally:
            db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cid})
            db.commit()

    def test_open_foreign_row_stays_intact(self, db, foreign_rows):
        """With the clock a year ahead, only the row of the test itself changes."""
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, AUDIT, "auditoria", 0, None)
        db.commit()
        try:
            now = db.execute(text("SELECT NOW()")).scalar()
            count_value = clean(now=now + timedelta(days=365), scope={"tareas_async": [tid]})
            assert count_value == {
                "tareas_async": 1,
                "auditoria_corridas": 0,
                "calibraciones": 0,
                "escenarios": 0,
                "comandos_scada": 0,
            }
            assert _row(db, tid)["estado"] == "FAILED"
            assert _foreign_statuses(db, foreign_rows) == ("IN_PROGRESS", "ejecutando", "auditando", "ejecutando")
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_without_scope_it_cleans_everything_overdue(self, db, foreign_rows, monkeypatch):
        """
        What the *beat* does. It runs inside a transaction that is rolled back: that tests the global
        cleanup without leaving anything of the database in error.
        """
        from api.tasks import maintenance_tasks

        conn = maintenance_tasks.engine.connect()
        external = conn.begin()

        @contextmanager
        def _savepoint():
            with conn.begin_nested():
                yield conn

        monkeypatch.setattr(maintenance_tasks, "engine", SimpleNamespace(begin=_savepoint))
        try:
            clean()
            seen = lambda sql, p: conn.execute(text(sql), p).scalar()  # noqa: E731
            assert seen("SELECT status AS estado FROM async_tasks WHERE id=:t", {"t": foreign_rows.tid}) == "FAILED"
            assert seen("SELECT status AS estado FROM audit_runs WHERE id=:r", {"r": foreign_rows.run_id}) == "error"
            assert (
                seen("SELECT status AS estado FROM calibrations WHERE id=:c", {"c": foreign_rows.calibration})
                == "error"
            )
        finally:
            external.rollback()
            conn.close()
        assert _foreign_statuses(db, foreign_rows) == ("IN_PROGRESS", "ejecutando", "auditando", "ejecutando")

    def test_task_query_reports_the_cleanup_failure(self, client, admin_token, db):
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, AUDIT, "auditoria", 0, None)
        db.commit()
        try:
            now = db.execute(text("SELECT NOW()")).scalar()
            clean(now=now + timedelta(seconds=2 * task_limit(AUDIT) + 5), scope={"tareas_async": [tid]})
            r = client.get(f"/api/v1/tareas/{tid}", headers=_auth(admin_token))
            assert r.status_code == 200
            assert r.json()["state"] == "FAILURE" and "Sin respuesta del worker" in r.json()["error"]
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()


# ───────────────────────────── Domain idempotency ──────────────────────────────────


class TestDomainIdempotency:
    def test_completed_audit_is_not_repeated_and_redelivery_does_not_duplicate(
        self, db, project, monkeypatch, tmp_path
    ):
        from api.services import documents
        from api.services.audit import service

        monkeypatch.setenv("AUDIT_DIR", str(tmp_path))
        # F11: the project file and the audit opinion go to the object storage (temporary)
        monkeypatch.setenv("ALMACEN_DIR", str(tmp_path / "almacen"))
        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache"))
        content = b"[TITLE]\nF3\n[END]\n"
        db.execute(
            text("UPDATE audit_projects SET file_path = :r, file_sha256 = :s WHERE id = :p"),
            {
                "r": documents.save_bytes(f"auditoria/{project}/proyecto.inp", content),
                "s": documents.sha256_bytes(content),
                "p": project,
            },
        )
        db.commit()
        calls = []

        def run_audit(*a, **k):
            calls.append(1)
            finding = {
                "escenario": "estatico",
                "regla_codigo": "P_MAX_EST",
                "articulo": "x",
                "severidad": "incumple",
                "elemento_tipo": "nodo",
                "elemento_id": "N1",
                "valor": 60.0,
                "limite": 50.0,
                "unidad": "mca",
                "hora": 0.0,
                "mensaje": "prueba",
                "lon": None,
                "lat": None,
            }
            return {
                "modo": "PDD",
                "escenarios": {},
                "hallazgos": [finding],
                "veredicto": "RECHAZADO",
                "resumen": {"incumplimientos": 1, "advertencias": 0},
            }

        monkeypatch.setattr(service.rules_engine, "run_audit", run_audit)
        monkeypatch.setattr(service.opinion, "generate_pdf", lambda path, d: Path(path).write_bytes(b"%PDF"))
        run_id = _run(db, project, None, "ejecutando")  # as if the worker had died halfway
        db.execute(
            text("""
            INSERT INTO audit_findings (run_id, project_id, scenario, rule_code, article, severity,
                                        element_type, element_id, message)
            VALUES (:r, :p, 'estatico', 'P_MAX_EST', 'x', 'incumple', 'nodo', 'N1', 'parcial')
        """),
            {"r": run_id, "p": project},
        )
        db.commit()

        service.execute_run(db, run_id)
        service.execute_run(db, run_id)
        assert calls == [1], "un run completado no se vuelve a auditar"
        n = db.execute(text("SELECT COUNT(*) FROM audit_findings WHERE run_id=:r"), {"r": run_id}).scalar()
        assert n == 1, "la reentrega borró los hallazgos parciales del intento caído"

    def test_report_with_the_same_task_id_is_not_duplicated(self, db, monkeypatch, tmp_path):
        from api.tasks.report_tasks import generate_weekly_pdf

        monkeypatch.setenv("REPORTES_DIR", str(tmp_path))
        monkeypatch.setenv("ALMACEN_DIR", str(tmp_path / "almacen"))  # F11: the PDF goes to the storage
        tid = f"f03-{uuid.uuid4()}"
        try:
            a = generate_weekly_pdf.apply(args=["cerete"], task_id=tid).get()
            b = generate_weekly_pdf.apply(args=["cerete"], task_id=tid).get()
            assert a["reporte_id"] == b["reporte_id"]
            assert db.execute(text("SELECT COUNT(*) FROM generated_reports WHERE task_id=:t"), {"t": tid}).scalar() == 1
            assert len(list((tmp_path / "almacen" / "reportes").glob("*.pdf"))) == 1
        finally:
            db.rollback()
            db.execute(text("ALTER TABLE generated_reports DISABLE TRIGGER trigger_generated_reports_immutable"))
            db.execute(text("DELETE FROM generated_reports WHERE task_id = :t"), {"t": tid})
            db.execute(text("ALTER TABLE generated_reports ENABLE TRIGGER trigger_generated_reports_immutable"))
            db.commit()


# ─────────────── Hecho cuando: a real worker dies in the middle of an audit ────────────────


def _wait(condition, seconds, what):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        value = condition()
        if value:
            return value
        time.sleep(0.5)
    raise AssertionError(f"Tiempo agotado esperando: {what}")


class _Worker:
    """Real Celery worker in a separate process, with its own queue."""

    def __init__(self, queue, folder, extra_environment=None):
        env = {
            **os.environ,
            "PYTHONPATH": f"{ROOT / 'src'}{os.pathsep}{ROOT}",
            "AQ_PRUEBA_DIR": str(folder),
            "AUDIT_DIR": str(folder / "dictamenes"),
            **(extra_environment or {}),
        }
        self.log = open(folder / f"worker_{uuid.uuid4().hex[:6]}.log", "w")
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "tests.slow_celery",
                "worker",
                "-Q",
                queue,
                "-c",
                "1",
                "-P",
                "prefork",
                "--without-gossip",
                "--without-mingle",
                "--without-heartbeat",
                "-n",
                f"f03-{uuid.uuid4().hex[:8]}@%h",
                "--loglevel=info",
            ],
            cwd=ROOT,
            env=env,
            stdout=self.log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def kill_all(self):
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.proc.wait(timeout=30)
        self.log.close()


@pytest.fixture
def isolated_queue(tmp_path):
    """Own queue so no other worker (CI or development) takes the task."""
    from api.core.sessions import redis_client

    queue = f"f03_prueba_{uuid.uuid4().hex[:8]}"
    (tmp_path / "dictamenes").mkdir()
    workers = []
    yield SimpleNamespace(name=queue, folder=tmp_path, workers=workers)
    for w in workers:
        w.kill_all()
    cli = redis_client()
    cli.delete(queue)
    for key, value in cli.hgetall("unacked").items():  # unacknowledged messages of this queue
        if queue in (value.decode() if isinstance(value, bytes) else value):
            cli.hdel("unacked", key)
            cli.zrem("unacked_index", key)


def _queued_audit(client, token, db, queue):
    """Real project + run + record, sent to the test queue (as enqueue would)."""
    from fixtures.demo_examples import DEMO_POPULATION

    r = client.post(
        "/api/v1/auditoria/proyectos",
        headers=_auth(token),
        data={"nombre": "F3 worker caído", "tipo": "diseno_nuevo", "poblacion_diseno": str(DEMO_POPULATION)},
        files={"file": ("proyecto.inp", EXAMPLE.read_bytes(), "text/plain")},
    )
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    tid = str(uuid.uuid4())
    run_id = db.execute(
        text("""
        INSERT INTO audit_runs (project_id, status, task_id) VALUES (:p, 'pendiente', :t) RETURNING id
    """),
        {"p": pid, "t": tid},
    ).scalar()
    tracked_task.register(db, tid, AUDIT, "auditoria", run_id, None)
    db.commit()
    celery_app.send_task(AUDIT, args=[run_id], task_id=tid, queue=queue)
    return SimpleNamespace(pid=pid, run_id=run_id, tid=tid)


def _run_status(db, run_id):
    db.rollback()
    return db.execute(
        text("SELECT status AS estado, error, verdict AS veredicto FROM audit_runs WHERE id=:r"), {"r": run_id}
    ).fetchone()


@pytest.fixture
def delete_projects(db):
    before = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()}
    yield
    db.rollback()
    new_items = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()} - before
    if new_items:
        db.execute(
            text(
                "DELETE FROM async_tasks WHERE task_type='auditoria' AND reference_id IN "
                "(SELECT id FROM audit_runs WHERE project_id = ANY(:i))"
            ),
            {"i": list(new_items)},
        )
        db.execute(text("DELETE FROM audit_projects WHERE id = ANY(:i)"), {"i": list(new_items)})
        db.commit()


@pytest.mark.usefixtures("foreign_rows")
class TestWorkerDownMidAudit:
    def test_the_task_process_dies_and_is_retried(self, client, admin_token, db, isolated_queue, delete_projects):
        """task_reject_on_worker_lost: the message goes back to the queue and the same worker retries it."""
        aud = _queued_audit(client, admin_token, db, isolated_queue.name)
        w = _Worker(isolated_queue.name, isolated_queue.folder)
        isolated_queue.workers.append(w)

        start = isolated_queue.folder / "inicio_1"
        _wait(start.exists, 90, "que la auditoría empiece")
        assert _run_status(db, aud.run_id)[0] == "ejecutando"

        os.kill(int(start.read_text()), signal.SIGKILL)  # the process that audits dies
        (isolated_queue.folder / "liberar").touch()

        # The run is completed inside the task; the async_tasks row, on leaving it (TrackedTask → mark_completed): both
        # are awaited, not only the run.
        _wait(
            lambda: _run_status(db, aud.run_id)[0] == "completado" and _row(db, aud.tid)["estado"] == "COMPLETED",
            180,
            "el reintento",
        )
        assert (isolated_queue.folder / "inicio_2").exists()
        row = _row(db, aud.tid)
        assert row["estado"] == "COMPLETED" and row["intentos"] == 2
        # Clean example: approved (with observations only if there are pending rules, F26)
        assert _run_status(db, aud.run_id)[2] in ("APROBADO", "APROBADO_CON_OBSERVACIONES")

    def test_the_whole_worker_dies_cleanup_marks_error_and_then_it_is_retried(
        self, client, admin_token, db, isolated_queue, delete_projects
    ):
        aud = _queued_audit(client, admin_token, db, isolated_queue.name)
        w = _Worker(isolated_queue.name, isolated_queue.folder)
        isolated_queue.workers.append(w)
        _wait((isolated_queue.folder / "inicio_1").exists, 90, "que la auditoría empiece")
        w.kill_all()  # SIGKILL to the worker and its children: nobody acknowledges or reports anything

        assert _run_status(db, aud.run_id)[0] == "ejecutando"
        assert _row(db, aud.tid)["estado"] == "IN_PROGRESS"

        # Before the cleanup time it is not touched; past 2× the limit, explicit error. The run counts from its
        # creation and the task from when the worker started it.
        created = db.execute(
            text("SELECT started_at AS iniciado_en FROM audit_runs WHERE id=:r"), {"r": aud.run_id}
        ).scalar()
        started = _row(db, aud.tid)["iniciado_en"]
        double = 2 * task_limit(AUDIT)
        my_rows = {"tareas_async": [aud.tid], "auditoria_corridas": [aud.run_id]}
        clean(now=created + timedelta(seconds=double - 1), scope=my_rows)
        assert _run_status(db, aud.run_id)[0] == "ejecutando"
        assert _row(db, aud.tid)["estado"] == "IN_PROGRESS"
        clean(now=started + timedelta(seconds=double + 1), scope=my_rows)
        status, error, _ = _run_status(db, aud.run_id)
        assert status == "error" and "Sin respuesta del worker" in error
        assert _row(db, aud.tid)["estado"] == "FAILED"
        r = client.get(f"/api/v1/tareas/{aud.tid}", headers=_auth(admin_token))
        assert r.json()["state"] == "FAILURE"

        # Redis redelivers the unacknowledged message (here with a 3 s visibility instead of the production one) and
        # the task is retried until it finishes.
        (isolated_queue.folder / "liberar").touch()
        time.sleep(4)
        isolated_queue.workers.append(
            _Worker(isolated_queue.name, isolated_queue.folder, {"CELERY_VISIBILITY_TIMEOUT_S": "3"})
        )
        # The run is completed inside the task; the async_tasks row, on leaving it (TrackedTask → mark_completed): both
        # are awaited, not only the run.
        _wait(
            lambda: _run_status(db, aud.run_id)[0] == "completado" and _row(db, aud.tid)["estado"] == "COMPLETED",
            180,
            "la reentrega",
        )
        row = _row(db, aud.tid)
        assert row["estado"] == "COMPLETED" and row["intentos"] == 2
