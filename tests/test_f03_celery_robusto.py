"""
F3 — Celery robusto.

Cubre: acks tardíos y reentrega si el worker muere, límites de tiempo por
tarea, `task_routes` como única fuente de las colas, la base TareaRastreada
(estado, intentos, idempotencia, abandono explícito), la limpieza periódica
de registros colgados y la prueba de "Hecho cuando": un worker real que muere
a mitad de una auditoría.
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

RAIZ = Path(__file__).resolve().parent.parent
EJEMPLO = RAIZ / "epanet" / "ejemplos" / "proyecto_nuevo_epsg9377.inp"
AUDITORIA = "api.tasks.audit_tasks.run_audit_task"


def _auth(t):
    return {"Authorization": f"Bearer {t}"}


def _tareas_registradas():
    celery_app.loader.import_default_modules()
    return {n: t for n, t in celery_app.tasks.items() if not n.startswith(("celery.", "tests."))}


def _cola(nombre):
    return celery_app.amqp.router.route({}, nombre)["queue"].name


# ───────────────────────────── Configuración ─────────────────────────────


class TestConfiguracion:
    def test_acks_tardios_y_reentrega_si_muere_el_worker(self):
        conf = celery_app.conf
        assert conf.task_acks_late is True
        assert conf.task_reject_on_worker_lost is True
        assert conf.result_expires and conf.result_expires > 0

    def test_visibilidad_de_redis_supera_la_limpieza(self):
        """Redis reentrega después de que la limpieza ya marcó el error (2× el límite)."""
        vis = celery_app.conf.broker_transport_options["visibility_timeout"]
        assert vis > 2 * max(duro for _, duro in LIMITS.values())

    def test_cada_tarea_tiene_ruta_y_limite_propio(self):
        for nombre, tarea in _tareas_registradas().items():
            assert nombre in LIMITS, f"{nombre} sin límite propio en LIMITES"
            blando, duro = LIMITS[nombre]
            assert 0 < blando < duro, nombre
            assert (tarea.soft_time_limit, tarea.time_limit) == (blando, duro), nombre
            assert _cola(nombre) != "celery", f"{nombre} sin ruta en task_routes"

    def test_todas_heredan_de_tarea_rastreada(self):
        for nombre, tarea in _tareas_registradas().items():
            assert isinstance(tarea, tracked_task.TrackedTask), nombre

    def test_stumpy_y_nhits_van_a_la_cola_ml(self):
        """Antes el decorador decía `general` y el beat `ml`: según quién la enviara iba a una u otra."""
        for nombre in ("api.tasks.ai_tasks.detect_stumpy_anomalies", "api.tasks.ai_tasks.train_nhits"):
            assert _cola(nombre) == "ml"
            assert getattr(celery_app.tasks[nombre], "queue", None) is None

    def test_simulacion_manual_va_a_la_cola_interactiva(self):
        assert _cola("tasks.simulation_tasks.simulate_network_interactive") == "simulation_interactive"
        assert _cola("tasks.simulation_tasks.simulate_network_task") == "simulation_batch"

    def test_nadie_fija_la_cola_fuera_de_task_routes(self):
        """`queue=` solo puede aparecer en core/celery_app.py (task_routes)."""
        culpables = []
        for ruta in (RAIZ / "src").rglob("*.py"):
            if ruta.name == "celery_app.py" and ruta.parent.name == "core":
                continue
            for n, linea in enumerate(ruta.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"\bqueue\s*=", linea) and not linea.lstrip().startswith("#"):
                    culpables.append(f"{ruta.relative_to(RAIZ)}:{n}")
        assert not culpables, culpables

    def test_beat_sin_cola_y_con_limpieza(self):
        sched = celery_app.conf.beat_schedule
        assert "clean-stuck-tasks" in sched
        for clave, cfg in sched.items():
            assert "queue" not in cfg.get("options", {}), clave

    @staticmethod
    def _queues_by_worker(compose_file: str) -> dict[str, set[str]]:
        """Queues each worker of a Compose file consumes (``--queues=``; the production ML worker has them in its image)."""
        services = yaml.safe_load((RAIZ / compose_file).read_text(encoding="utf-8"))["services"]
        found: dict[str, set[str]] = {}
        for name, service in services.items():
            command = service.get("command") or ""
            command = command if isinstance(command, str) else " ".join(command)
            m = re.search(r"--queues=(\S+)", command)
            if m:
                found[name] = set(m.group(1).split(","))
            elif name == "worker-ml":
                image = re.search(r'"--queues=([^"]+)"', (RAIZ / "Dockerfile.prod").read_text(encoding="utf-8"))
                assert image, "La imagen de worker-ml no declara sus colas"
                found[name] = set(image.group(1).split(","))
            else:
                assert not re.search(r"celery .*\bworker\b", command), f"{compose_file}: {name} sin --queues"
        return found

    @pytest.mark.parametrize("compose_file", ["docker-compose.yml", "docker-compose.prod.yml"])
    def test_cada_cola_tiene_un_worker(self, compose_file):
        """E0i3: una cola sin consumidor deja sus tareas esperando para siempre."""
        workers = self._queues_by_worker(compose_file)
        consumed = set().union(*workers.values())
        # ``celery`` recibe las tareas que no estén en task_routes
        required = {route["queue"] for route in TASK_ROUTES.values()} | {celery_app.conf.task_default_queue}
        assert required <= consumed, f"{compose_file}: colas sin worker {required - consumed}"
        # Un nombre viejo o mal escrito en ``--queues`` tampoco pasa (``simulation``: cola del plan, aún sin tareas)
        assert consumed <= required | {"simulation"}, f"{compose_file}: colas que nadie usa {consumed - required}"

    def test_workers_de_simulacion_con_limite_de_memoria(self):
        svc = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        for nombre in ("worker-sim", "worker-sim-interactivo", "worker-auditoria"):
            assert "--max-memory-per-child" in svc[nombre]["command"], nombre

    def test_workers_reciclan_el_proceso_hijo(self):
        """F27b: los workers retenían memoria entre tareas; se reciclan por tareas y por memoria."""
        svc = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        for nombre in ("worker-general", "worker-sim", "worker-sim-interactivo", "worker-auditoria"):
            cmd = svc[nombre]["command"]
            assert "--max-tasks-per-child=${CELERY_MAX_TAREAS_HIJO:-20}" in cmd, nombre
            assert "--max-memory-per-child=${CELERY_MAX_MEMORIA_HIJO_KB:-800000}" in cmd, nombre

    def test_flower_con_credenciales_y_solo_en_localhost(self):
        svc = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))["services"]
        flower = svc["flower"]
        assert flower["profiles"] == ["monitoreo"]
        assert all(str(p).startswith("127.0.0.1:") for p in flower["ports"])
        assert "FLOWER_BASIC_AUTH" in " ".join(flower["command"])


# ───────────────────────────── TareaRastreada ─────────────────────────────

_LLAMADAS = []


@celery_app.task(name="tests.f03.eco", bind=True)
def _eco(self, valor, fallar=False):
    _LLAMADAS.append(valor)
    if fallar:
        raise RuntimeError("fallo provocado")
    return valor


@pytest.fixture
def tarea_registrada(db):
    tid = f"f03-{uuid.uuid4()}"
    tracked_task.register(db, tid, "tests.f03.eco", "prueba", 0, None)
    db.commit()
    _LLAMADAS.clear()
    yield tid
    db.rollback()
    db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
    db.commit()


def _fila(db, tid):
    db.rollback()  # ver lo que confirmó otra conexión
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


class TestTareaRastreada:
    def test_registra_inicio_intentos_y_resultado(self, db, tarea_registrada):
        res = _eco.apply(args=[{"ok": 1}], task_id=tarea_registrada)
        assert res.successful()
        fila = _fila(db, tarea_registrada)
        assert fila["estado"] == "COMPLETED" and fila["intentos"] == 1
        assert fila["resultado"] == {"ok": 1} and fila["iniciado_en"] is not None

    def test_el_fin_se_registra_antes_de_guardar_el_resultado(self, db, tarea_registrada):
        """
        Sin pasar por el tracer de Celery (ni on_success ni el backend): si el
        proceso muere justo después de guardar SUCCESS, el registro ya está
        COMPLETED. En el despliegue se vio "succeeded before the worker was
        lost" con el registro en IN_PROGRESS cuando esto se hacía en on_success.
        """
        _eco.push_request(id=tarea_registrada, retries=0)
        try:
            assert _eco("directo") == "directo"
        finally:
            _eco.pop_request()
        fila = _fila(db, tarea_registrada)
        assert fila["estado"] == "COMPLETED" and fila["resultado"] == "directo"

    def test_task_id_repetido_no_duplica_ni_repite(self, db, tarea_registrada):
        tracked_task.register(db, tarea_registrada, "tests.f03.eco", "prueba", 0, None)
        db.commit()
        assert db.execute(text("SELECT COUNT(*) FROM async_tasks WHERE id = :t"), {"t": tarea_registrada}).scalar() == 1
        _eco.apply(args=["a"], task_id=tarea_registrada)
        segunda = _eco.apply(args=["a"], task_id=tarea_registrada)
        assert segunda.result == "a"
        assert _LLAMADAS == ["a"], "una reentrega de una tarea ya completada no debe repetir el trabajo"

    def test_excepcion_queda_failed_con_el_motivo(self, db, tarea_registrada):
        res = _eco.apply(args=["x"], kwargs={"fallar": True}, task_id=tarea_registrada)
        assert res.failed()
        fila = _fila(db, tarea_registrada)
        assert fila["estado"] == "FAILED" and "fallo provocado" in fila["error"]

    def test_resultado_con_estado_error_queda_failed(self, db, tarea_registrada):
        _eco.apply(args=[{"estado": "error", "mensaje": "CSV sin filas válidas"}], task_id=tarea_registrada)
        fila = _fila(db, tarea_registrada)
        assert fila["estado"] == "FAILED" and fila["error"] == "CSV sin filas válidas"

    def test_demasiadas_reentregas_se_abandonan_de_forma_explicita(self, db, tarea_registrada):
        from api.core.sessions import redis_client

        cli = redis_client()
        clave = f"aq:celery:ejecuciones:{tarea_registrada}:0"
        cli.set(clave, 1 + tracked_task.max_redeliveries())  # el worker murió en todos los intentos previos
        try:
            res = _eco.apply(args=["no-corre"], task_id=tarea_registrada)
        finally:
            cli.delete(clave)
        assert res.failed() and isinstance(res.result, tracked_task.AbandonedTask)
        assert _LLAMADAS == []
        fila = _fila(db, tarea_registrada)
        assert fila["estado"] == "FAILED" and "abandonada" in fila["error"].lower()

    def test_fallo_pasa_a_error_el_registro_de_dominio(self, db, tarea_registrada, proyecto):
        run_id = _run(db, proyecto, tarea_registrada, "ejecutando")
        _eco.apply(args=["x"], kwargs={"fallar": True}, task_id=tarea_registrada)
        db.rollback()
        run = db.execute(text("SELECT status AS estado, error FROM audit_runs WHERE id = :r"), {"r": run_id}).fetchone()
        assert run[0] == "error" and "fallo provocado" in run[1]

    def test_encolar_registra_antes_de_enviar(self, db, monkeypatch):
        vistos = []

        def send_task(nombre, args=None, kwargs=None, task_id=None, **opts):
            fila = db.execute(
                text("SELECT status AS estado, time_limit_s AS limite_s FROM async_tasks WHERE id = :t"), {"t": task_id}
            ).fetchone()
            vistos.append((nombre, task_id, fila, opts))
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
            (nombre, enviado, fila, opts) = vistos[0]
            assert enviado == tid and fila[0] == "PENDIENTE"
            assert fila[1] == task_limit("api.tasks.report_tasks.generate_weekly_pdf")
            assert "queue" not in opts, "la cola la decide task_routes"
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_broker_caido_deja_el_registro_en_failed(self, db, monkeypatch):
        def send_task(*a, **k):
            raise ConnectionError("broker caído")

        monkeypatch.setattr(celery_app, "send_task", send_task)
        tid = str(uuid.uuid4())
        with pytest.raises(ConnectionError):
            tracked_task.enqueue(db, "tests.f03.eco", kind="prueba", reference_id=0, network_id=None, task_id=tid)
        try:
            fila = _fila(db, tid)
            assert fila["estado"] == "FAILED" and "broker caído" in fila["error"]
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()


# ───────────────────────────── Limpieza periódica ─────────────────────────────


@pytest.fixture
def proyecto(db):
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


def _run(db, pid, tid, estado):
    run_id = db.execute(
        text("""
        INSERT INTO audit_runs (project_id, status, task_id) VALUES (:p, :e, :t) RETURNING id
    """),
        {"p": pid, "e": estado, "t": tid},
    ).scalar()
    db.commit()
    return run_id


@pytest.fixture
def filas_ajenas(db):
    """
    Filas abiertas que NO crea el test (como las de otro usuario en una base
    con trabajo real), viejas para que cualquier reloj las alcance. Los tests
    de limpieza solo deben tocar sus propias filas (``ambito``): al terminar,
    estas siguen abiertas.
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
    tracked_task.register(db, tid, AUDITORIA, "auditoria", run_id, None)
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
    ajenas = SimpleNamespace(tid=tid, project=pid, run_id=run_id, calibration=cid)
    yield ajenas
    db.rollback()
    try:
        assert _estados_ajenos(db, ajenas) == ("IN_PROGRESS", "ejecutando", "auditando", "ejecutando"), (
            "la limpieza de un test tocó filas abiertas que no eran suyas"
        )
    finally:
        db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
        db.execute(text("DELETE FROM calibrations WHERE id = :c"), {"c": cid})
        db.execute(text("DELETE FROM audit_projects WHERE id = :p"), {"p": pid})
        db.commit()


def _estados_ajenos(db, a):
    db.rollback()
    return (
        db.execute(text("SELECT status AS estado FROM async_tasks WHERE id = :t"), {"t": a.tid}).scalar(),
        db.execute(text("SELECT status AS estado FROM audit_runs WHERE id = :r"), {"r": a.run_id}).scalar(),
        db.execute(text("SELECT status AS estado FROM audit_projects WHERE id = :p"), {"p": a.project}).scalar(),
        db.execute(text("SELECT status AS estado FROM calibrations WHERE id = :c"), {"c": a.calibration}).scalar(),
    )


@pytest.mark.usefixtures("filas_ajenas")
class TestLimpieza:
    def test_marca_error_solo_pasado_el_doble_del_limite(self, db, proyecto):
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, AUDITORIA, "auditoria", 0, None)
        run_id = _run(db, proyecto, tid, "ejecutando")
        db.execute(text("UPDATE async_tasks SET status='IN_PROGRESS', started_at=NOW() WHERE id=:t"), {"t": tid})
        db.commit()
        ahora = db.execute(text("SELECT NOW()")).scalar()
        doble = 2 * task_limit(AUDITORIA)
        try:
            mias = {"tareas_async": [tid], "auditoria_corridas": [run_id]}
            clean(now=ahora + timedelta(seconds=doble - 60), scope=mias)
            assert _fila(db, tid)["estado"] == "IN_PROGRESS"

            clean(now=ahora + timedelta(seconds=doble + 5), scope=mias)
            fila = _fila(db, tid)
            assert fila["estado"] == "FAILED" and f"{doble} s" in fila["error"]
            run = db.execute(
                text("SELECT status AS estado, error FROM audit_runs WHERE id=:r"), {"r": run_id}
            ).fetchone()
            assert run[0] == "error" and "Sin respuesta del worker" in run[1]
            assert (
                db.execute(text("SELECT status AS estado FROM audit_projects WHERE id=:p"), {"p": proyecto}).scalar()
                == "error"
            )
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_cada_tarea_usa_su_propio_limite(self, db):
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, "api.tasks.scada_tasks.simulate_before_operating", "prueba", 0, None)
        db.commit()
        ahora = db.execute(text("SELECT NOW()")).scalar()
        try:
            # SCADA: límite duro 180 s
            clean(now=ahora + timedelta(seconds=2 * 180 + 5), scope={"tareas_async": [tid]})
            assert _fila(db, tid)["estado"] == "FAILED"
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_run_sin_registro_de_tarea_tambien_se_limpia(self, db, proyecto):
        run_id = _run(db, proyecto, None, "pendiente")
        ahora = db.execute(text("SELECT NOW()")).scalar()
        clean(now=ahora + timedelta(seconds=2 * task_limit(AUDITORIA) + 5), scope={"auditoria_corridas": [run_id]})
        db.rollback()
        assert (
            db.execute(text("SELECT status AS estado FROM audit_runs WHERE id=:r"), {"r": run_id}).scalar() == "error"
        )

    def test_calibracion_colgada_pasa_a_error(self, db):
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
            ahora = db.execute(text("SELECT NOW()")).scalar()
            clean(now=ahora + timedelta(seconds=60), scope={"calibraciones": [cid]})
            db.rollback()
            assert (
                db.execute(text("SELECT status AS estado FROM calibrations WHERE id=:c"), {"c": cid}).scalar()
                == "ejecutando"
            )
            clean(
                now=ahora + timedelta(seconds=2 * task_limit("api.tasks.calibration.run_calibration_pipeline") + 5),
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

    def test_fila_ajena_abierta_sigue_intacta(self, db, filas_ajenas):
        """Con el reloj un año adelante, solo cambia la fila del propio test."""
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, AUDITORIA, "auditoria", 0, None)
        db.commit()
        try:
            ahora = db.execute(text("SELECT NOW()")).scalar()
            conteo = clean(now=ahora + timedelta(days=365), scope={"tareas_async": [tid]})
            assert conteo == {
                "tareas_async": 1,
                "auditoria_corridas": 0,
                "calibraciones": 0,
                "escenarios": 0,
                "comandos_scada": 0,
            }
            assert _fila(db, tid)["estado"] == "FAILED"
            assert _estados_ajenos(db, filas_ajenas) == ("IN_PROGRESS", "ejecutando", "auditando", "ejecutando")
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()

    def test_sin_ambito_limpia_todo_lo_vencido(self, db, filas_ajenas, monkeypatch):
        """
        Lo que hace el *beat*. Corre dentro de una transacción que se deshace:
        así se prueba la limpieza global sin dejar en error nada de la base.
        """
        from api.tasks import maintenance_tasks

        conn = maintenance_tasks.engine.connect()
        externa = conn.begin()

        @contextmanager
        def _punto_de_guardado():
            with conn.begin_nested():
                yield conn

        monkeypatch.setattr(maintenance_tasks, "engine", SimpleNamespace(begin=_punto_de_guardado))
        try:
            clean()
            visto = lambda sql, p: conn.execute(text(sql), p).scalar()  # noqa: E731
            assert visto("SELECT status AS estado FROM async_tasks WHERE id=:t", {"t": filas_ajenas.tid}) == "FAILED"
            assert visto("SELECT status AS estado FROM audit_runs WHERE id=:r", {"r": filas_ajenas.run_id}) == "error"
            assert (
                visto("SELECT status AS estado FROM calibrations WHERE id=:c", {"c": filas_ajenas.calibration})
                == "error"
            )
        finally:
            externa.rollback()
            conn.close()
        assert _estados_ajenos(db, filas_ajenas) == ("IN_PROGRESS", "ejecutando", "auditando", "ejecutando")

    def test_consulta_de_tarea_informa_el_fallo_de_la_limpieza(self, client, admin_token, db):
        tid = f"f03-{uuid.uuid4()}"
        tracked_task.register(db, tid, AUDITORIA, "auditoria", 0, None)
        db.commit()
        try:
            ahora = db.execute(text("SELECT NOW()")).scalar()
            clean(now=ahora + timedelta(seconds=2 * task_limit(AUDITORIA) + 5), scope={"tareas_async": [tid]})
            r = client.get(f"/api/v1/tareas/{tid}", headers=_auth(admin_token))
            assert r.status_code == 200
            assert r.json()["state"] == "FAILURE" and "Sin respuesta del worker" in r.json()["error"]
        finally:
            db.execute(text("DELETE FROM async_tasks WHERE id = :t"), {"t": tid})
            db.commit()


# ───────────────────────────── Idempotencia de dominio ─────────────────────────────


class TestIdempotenciaDominio:
    def test_auditoria_completada_no_se_repite_y_reentrega_no_duplica(self, db, proyecto, monkeypatch, tmp_path):
        from api.services import documents
        from api.services.audit import service

        monkeypatch.setenv("AUDIT_DIR", str(tmp_path))
        # F11: el archivo del proyecto y el dictamen van al almacén de objetos (temporal)
        monkeypatch.setenv("ALMACEN_DIR", str(tmp_path / "almacen"))
        monkeypatch.setenv("ALMACEN_CACHE_DIR", str(tmp_path / "cache"))
        contenido = b"[TITLE]\nF3\n[END]\n"
        db.execute(
            text("UPDATE audit_projects SET file_path = :r, file_sha256 = :s WHERE id = :p"),
            {
                "r": documents.save_bytes(f"auditoria/{proyecto}/proyecto.inp", contenido),
                "s": documents.sha256_bytes(contenido),
                "p": proyecto,
            },
        )
        db.commit()
        llamadas = []

        def auditar(*a, **k):
            llamadas.append(1)
            hallazgo = {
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
                "hallazgos": [hallazgo],
                "veredicto": "RECHAZADO",
                "resumen": {"incumplimientos": 1, "advertencias": 0},
            }

        monkeypatch.setattr(service.rules_engine, "run_audit", auditar)
        monkeypatch.setattr(service.opinion, "generate_pdf", lambda ruta, d: Path(ruta).write_bytes(b"%PDF"))
        run_id = _run(db, proyecto, None, "ejecutando")  # como si el worker hubiera muerto a mitad
        db.execute(
            text("""
            INSERT INTO audit_findings (run_id, project_id, scenario, rule_code, article, severity,
                                        element_type, element_id, message)
            VALUES (:r, :p, 'estatico', 'P_MAX_EST', 'x', 'incumple', 'nodo', 'N1', 'parcial')
        """),
            {"r": run_id, "p": proyecto},
        )
        db.commit()

        service.execute_run(db, run_id)
        service.execute_run(db, run_id)
        assert llamadas == [1], "un run completado no se vuelve a auditar"
        n = db.execute(text("SELECT COUNT(*) FROM audit_findings WHERE run_id=:r"), {"r": run_id}).scalar()
        assert n == 1, "la reentrega borró los hallazgos parciales del intento caído"

    def test_reporte_con_el_mismo_task_id_no_se_duplica(self, db, monkeypatch, tmp_path):
        from api.tasks.report_tasks import generate_weekly_pdf

        monkeypatch.setenv("REPORTES_DIR", str(tmp_path))
        monkeypatch.setenv("ALMACEN_DIR", str(tmp_path / "almacen"))  # F11: el PDF va al almacén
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


# ─────────────── Hecho cuando: un worker real muere a mitad de una auditoría ───────────────


def _esperar(condicion, segundos, que):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        valor = condicion()
        if valor:
            return valor
        time.sleep(0.5)
    raise AssertionError(f"Tiempo agotado esperando: {que}")


class _Worker:
    """Worker Celery real en un proceso aparte, con su propia cola."""

    def __init__(self, cola, carpeta, entorno_extra=None):
        env = {
            **os.environ,
            "PYTHONPATH": f"{RAIZ / 'src'}{os.pathsep}{RAIZ}",
            "AQ_PRUEBA_DIR": str(carpeta),
            "AUDIT_DIR": str(carpeta / "dictamenes"),
            **(entorno_extra or {}),
        }
        self.log = open(carpeta / f"worker_{uuid.uuid4().hex[:6]}.log", "w")
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "tests.celery_lento",
                "worker",
                "-Q",
                cola,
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
            cwd=RAIZ,
            env=env,
            stdout=self.log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def matar_todo(self):
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.proc.wait(timeout=30)
        self.log.close()


@pytest.fixture
def cola_aislada(tmp_path):
    """Cola propia para que ningún otro worker (CI o desarrollo) tome la tarea."""
    from api.core.sessions import redis_client

    cola = f"f03_prueba_{uuid.uuid4().hex[:8]}"
    (tmp_path / "dictamenes").mkdir()
    workers = []
    yield SimpleNamespace(name=cola, folder=tmp_path, workers=workers)
    for w in workers:
        w.matar_todo()
    cli = redis_client()
    cli.delete(cola)
    for clave, valor in cli.hgetall("unacked").items():  # mensajes sin confirmar de esta cola
        if cola in (valor.decode() if isinstance(valor, bytes) else valor):
            cli.hdel("unacked", clave)
            cli.zrem("unacked_index", clave)


def _auditoria_encolada(client, token, db, cola):
    """Proyecto real + run + registro, enviado a la cola de prueba (como lo haría encolar)."""
    from fixtures.ejemplos_demo import POBLACION_DEMO

    r = client.post(
        "/api/v1/auditoria/proyectos",
        headers=_auth(token),
        data={"nombre": "F3 worker caído", "tipo": "diseno_nuevo", "poblacion_diseno": str(POBLACION_DEMO)},
        files={"file": ("proyecto.inp", EJEMPLO.read_bytes(), "text/plain")},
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
    tracked_task.register(db, tid, AUDITORIA, "auditoria", run_id, None)
    db.commit()
    celery_app.send_task(AUDITORIA, args=[run_id], task_id=tid, queue=cola)
    return SimpleNamespace(pid=pid, run_id=run_id, tid=tid)


def _estado_run(db, run_id):
    db.rollback()
    return db.execute(
        text("SELECT status AS estado, error, verdict AS veredicto FROM audit_runs WHERE id=:r"), {"r": run_id}
    ).fetchone()


@pytest.fixture
def borrar_proyectos(db):
    antes = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()}
    yield
    db.rollback()
    nuevos = {r[0] for r in db.execute(text("SELECT id FROM audit_projects")).fetchall()} - antes
    if nuevos:
        db.execute(
            text(
                "DELETE FROM async_tasks WHERE task_type='auditoria' AND reference_id IN "
                "(SELECT id FROM audit_runs WHERE project_id = ANY(:i))"
            ),
            {"i": list(nuevos)},
        )
        db.execute(text("DELETE FROM audit_projects WHERE id = ANY(:i)"), {"i": list(nuevos)})
        db.commit()


@pytest.mark.usefixtures("filas_ajenas")
class TestWorkerCaidoAMitadDeAuditoria:
    def test_muere_el_proceso_de_la_tarea_y_se_reintenta(self, client, admin_token, db, cola_aislada, borrar_proyectos):
        """task_reject_on_worker_lost: el mensaje vuelve a la cola y el mismo worker lo reintenta."""
        aud = _auditoria_encolada(client, admin_token, db, cola_aislada.name)
        w = _Worker(cola_aislada.name, cola_aislada.folder)
        cola_aislada.workers.append(w)

        inicio = cola_aislada.folder / "inicio_1"
        _esperar(inicio.exists, 90, "que la auditoría empiece")
        assert _estado_run(db, aud.run_id)[0] == "ejecutando"

        os.kill(int(inicio.read_text()), signal.SIGKILL)  # muere el proceso que audita
        (cola_aislada.folder / "liberar").touch()

        # El run se completa dentro de la tarea; la fila de tareas_async, al salir de ella
        # (TareaRastreada → marcar_completada): se esperan las dos, no solo el run.
        _esperar(
            lambda: _estado_run(db, aud.run_id)[0] == "completado" and _fila(db, aud.tid)["estado"] == "COMPLETED",
            180,
            "el reintento",
        )
        assert (cola_aislada.folder / "inicio_2").exists()
        fila = _fila(db, aud.tid)
        assert fila["estado"] == "COMPLETED" and fila["intentos"] == 2
        # Ejemplo limpio: aprobado (con observaciones solo si hay reglas pendientes, F26)
        assert _estado_run(db, aud.run_id)[2] in ("APROBADO", "APROBADO_CON_OBSERVACIONES")

    def test_muere_el_worker_entero_la_limpieza_marca_error_y_luego_se_reintenta(
        self, client, admin_token, db, cola_aislada, borrar_proyectos
    ):
        aud = _auditoria_encolada(client, admin_token, db, cola_aislada.name)
        w = _Worker(cola_aislada.name, cola_aislada.folder)
        cola_aislada.workers.append(w)
        _esperar((cola_aislada.folder / "inicio_1").exists, 90, "que la auditoría empiece")
        w.matar_todo()  # SIGKILL al worker y a sus hijos: nadie confirma ni informa nada

        assert _estado_run(db, aud.run_id)[0] == "ejecutando"
        assert _fila(db, aud.tid)["estado"] == "IN_PROGRESS"

        # Antes del tiempo de limpieza no se toca; pasado 2× el límite, error explícito.
        # El run cuenta desde su creación y la tarea desde que el worker la empezó.
        creado = db.execute(
            text("SELECT started_at AS iniciado_en FROM audit_runs WHERE id=:r"), {"r": aud.run_id}
        ).scalar()
        iniciado = _fila(db, aud.tid)["iniciado_en"]
        doble = 2 * task_limit(AUDITORIA)
        mias = {"tareas_async": [aud.tid], "auditoria_corridas": [aud.run_id]}
        clean(now=creado + timedelta(seconds=doble - 1), scope=mias)
        assert _estado_run(db, aud.run_id)[0] == "ejecutando"
        assert _fila(db, aud.tid)["estado"] == "IN_PROGRESS"
        clean(now=iniciado + timedelta(seconds=doble + 1), scope=mias)
        estado, error, _ = _estado_run(db, aud.run_id)
        assert estado == "error" and "Sin respuesta del worker" in error
        assert _fila(db, aud.tid)["estado"] == "FAILED"
        r = client.get(f"/api/v1/tareas/{aud.tid}", headers=_auth(admin_token))
        assert r.json()["state"] == "FAILURE"

        # Redis reentrega el mensaje sin confirmar (aquí con visibilidad de 3 s
        # en vez de la de producción) y la tarea se reintenta hasta terminar.
        (cola_aislada.folder / "liberar").touch()
        time.sleep(4)
        cola_aislada.workers.append(
            _Worker(cola_aislada.name, cola_aislada.folder, {"CELERY_VISIBILITY_TIMEOUT_S": "3"})
        )
        # El run se completa dentro de la tarea; la fila de tareas_async, al salir de ella
        # (TareaRastreada → marcar_completada): se esperan las dos, no solo el run.
        _esperar(
            lambda: _estado_run(db, aud.run_id)[0] == "completado" and _fila(db, aud.tid)["estado"] == "COMPLETED",
            180,
            "la reentrega",
        )
        fila = _fila(db, aud.tid)
        assert fila["estado"] == "COMPLETED" and fila["intentos"] == 2
