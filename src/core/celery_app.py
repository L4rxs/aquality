# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aquality's Celery application.

F3 (robust Celery):
- ``task_acks_late`` + ``task_reject_on_worker_lost``: if a worker dies halfway through a
  task, the message goes back to the queue and is retried instead of being lost.
  ``core.tracked_task.TrackedTask`` (base of every task) limits the redeliveries and
  leaves an explicit error when they run out.
- Time limits PER TASK in ``LIMITS`` (soft, hard). The soft one raises
  SoftTimeLimitExceeded inside the task, which marks it as an error.
- ``task_routes`` is the only source of truth for the queues: neither the decorators, nor
  ``send_task``, nor the beat give a ``queue=``.
- The periodic cleanup (``clean_stuck_tasks``) marks as ``error`` whatever has been
  pending or running for more than twice its limit.
"""

import os

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_init

from core.config import settings

# WNTR queues (week 1, R5). Both with concurrency=1 per worker, but on different workers: a simulation requested live
# (scenario, remote control, network upload, calibration, manual simulation) does not wait behind the hourly beat or
# the water quality run.
QUEUE_SIM_INTERACTIVE = "simulacion_interactiva"
QUEUE_SIM_BATCH = "simulacion_batch"
# Week 3: project audits in their own queue (they do not compete with operations)
QUEUE_AUDIT = "auditoria"
QUEUE_DEFAULT = "general"
QUEUE_ML = "ml"

# ─── Time limits per task: (soft, hard) in seconds ──────────────────────────
DEFAULT_LIMIT = (270, 300)
LIMITS = {
    # WNTR simulation
    "tasks.simulation_tasks.simulate_red_task": (240, 300),
    "tasks.simulation_tasks.simular_red_interactiva": (240, 300),
    "tasks.simulation_tasks.simulate_all_redes_task": (100, 120),  # only enqueues
    "api.tasks.quality_tasks.simular_calidad_agua": (270, 300),
    "api.tasks.confianza_tasks.recalcular_confianza_task": (270, 300),
    # Interactivas
    "api.tasks.scenarios.run_scenario_simulation": (270, 300),
    # F4: two simulations of the full network (v9, 1592 nodes: about 2 s)
    "api.tasks.scenarios.analizar_cierre": (170, 180),
    # E0m: full network with and without the failure, up to 95 h
    "api.tasks.contingency_tasks.analyze_contingency": (170, 180),
    # F12: model at the time of the visit + Monte Carlo (30 samples) at that time
    "api.tasks.visitas_tasks.simular_plan_visita": (170, 180),
    "api.tasks.calibration.run_calibration_pipeline": (270, 300),
    "api.tasks.scada_tasks.simular_antes_de_operar": (120, 180),
    "api.tasks.redes_tasks.run_red_upload_pipeline": (270, 300),
    # F27 step 0A: preliminary report of an import (reading, diagnosis and trial simulation)
    "api.tasks.redes_tasks.analizar_importacion": (270, 300),
    # Project audit (72 h EPS + fire)
    "api.tasks.auditoria_tasks.ejecutar_auditoria_task": (1700, 1800),
    # General
    "api.tasks.report_tasks.generar_pdf_semanal": (270, 300),
    "api.tasks.balance_tasks.calcular_balance_hidrico": (270, 300),
    "api.tasks.telemetry_tasks.agregar_fusionar_telemetria": (240, 270),  # every 5 min
    "api.tasks.telemetry_tasks.limpiar_telemetria_raw": (270, 300),
    # F8: create future partitions and apply the retention
    "api.tasks.particiones_tasks.mantener_particiones": (270, 300),
    "api.tasks.bi_refresh_tasks.refrescar_vistas_bi": (270, 300),
    "api.tasks.bi_maintenance_tasks.vacuum_analyze_bi": (270, 300),
    "api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas": (50, 60),
    "observability.check_system_health": (50, 60),
    # AI (only with the worker of the `ml` profile)
    "api.tasks.ai_tasks.entrenar_nhits": (270, 300),
    "api.tasks.ai_tasks.detectar_anomalias_stumpy": (240, 270),  # every 5 min
}


def task_limit(name: str) -> int:
    """Hard limit (s) of a task; the cleanup uses twice as much."""
    return LIMITS.get(name, DEFAULT_LIMIT)[1]


# ─── Routes: the only source of truth for the queues ────────────────────────
TASK_ROUTES = {
    # WNTR — periodic (beat)
    "tasks.simulation_tasks.simulate_red_task": {"queue": QUEUE_SIM_BATCH},
    "tasks.simulation_tasks.simulate_all_redes_task": {"queue": QUEUE_SIM_BATCH},
    "api.tasks.quality_tasks.*": {"queue": QUEUE_SIM_BATCH},
    "api.tasks.confianza_tasks.*": {"queue": QUEUE_SIM_BATCH},
    "api.tasks.auditoria_tasks.*": {"queue": QUEUE_AUDIT},
    # WNTR — interactive (started by a user)
    "tasks.simulation_tasks.simular_red_interactiva": {"queue": QUEUE_SIM_INTERACTIVE},
    "api.tasks.scenarios.*": {"queue": QUEUE_SIM_INTERACTIVE},
    "api.tasks.contingency_tasks.*": {"queue": QUEUE_SIM_INTERACTIVE},
    "api.tasks.visitas_tasks.*": {"queue": QUEUE_SIM_INTERACTIVE},
    "api.tasks.calibration.*": {"queue": QUEUE_SIM_INTERACTIVE},
    "api.tasks.scada_tasks.*": {"queue": QUEUE_SIM_INTERACTIVE},
    "api.tasks.redes_tasks.*": {"queue": QUEUE_SIM_INTERACTIVE},
    # ML (worker of the `ml` profile)
    "api.tasks.ai_tasks.*": {"queue": QUEUE_ML},
    # General
    "api.tasks.balance_tasks.*": {"queue": QUEUE_DEFAULT},
    "api.tasks.telemetry_tasks.*": {"queue": QUEUE_DEFAULT},
    "api.tasks.report_tasks.*": {"queue": QUEUE_DEFAULT},
    "api.tasks.bi_refresh_tasks.*": {"queue": QUEUE_DEFAULT},
    "api.tasks.bi_maintenance_tasks.*": {"queue": QUEUE_DEFAULT},
    "api.tasks.mantenimiento_tasks.*": {"queue": QUEUE_DEFAULT},
    "api.tasks.particiones_tasks.*": {"queue": QUEUE_DEFAULT},
    "observability.*": {"queue": QUEUE_DEFAULT},
}

celery_app = Celery(
    "aquality",
    broker=settings.redis_url,
    backend=settings.redis_url,
    task_cls="core.tracked_task:TrackedTask",
    include=[
        "api.tasks.simulation_tasks",
        "api.tasks.calibration",
        "api.tasks.scenarios",
        "api.tasks.contingency_tasks",
        "api.tasks.ai_tasks",
        "api.tasks.balance_tasks",
        "api.tasks.quality_tasks",
        "api.tasks.report_tasks",
        "api.tasks.telemetry_tasks",
        "api.tasks.redes_tasks",
        "api.tasks.scada_tasks",
        "api.tasks.observability_tasks",
        "api.tasks.bi_refresh_tasks",
        "api.tasks.bi_maintenance_tasks",
        "api.tasks.confianza_tasks",
        "api.tasks.auditoria_tasks",
        "api.tasks.mantenimiento_tasks",
        "api.tasks.particiones_tasks",
        "api.tasks.visitas_tasks",
    ],
)

_MAX_LIMIT = max(hard for _, hard in LIMITS.values())

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Bogota",
    enable_utc=True,
    task_track_started=True,
    # A dead worker does not lose the task: the message is acknowledged when it finishes and goes back to the queue if
    # the process running it dies.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Default limit; each task has its own in LIMITS (task_annotations)
    task_soft_time_limit=DEFAULT_LIMIT[0],
    task_time_limit=DEFAULT_LIMIT[1],
    task_annotations={name: {"soft_time_limit": soft, "time_limit": hard} for name, (soft, hard) in LIMITS.items()},
    result_expires=int(os.getenv("CELERY_RESULT_EXPIRES_S", str(3 * 24 * 3600))),
    # Redis redelivers an unacknowledged message after this time (worker completely dead). It must exceed the longest
    # task; it comes after the cleanup (2× the limit), so the record is already in error when it is retried.
    broker_transport_options={
        "visibility_timeout": int(os.getenv("CELERY_VISIBILITY_TIMEOUT_S", str(2 * _MAX_LIMIT + 600))),
    },
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    # Events for Flower and its Prometheus metrics endpoint
    worker_send_task_events=True,
    task_send_sent_event=True,
    task_routes=TASK_ROUTES,
)

celery_app.conf.beat_schedule = {
    "simulate-every-hour": {
        "task": "tasks.simulation_tasks.simulate_all_redes_task",
        "schedule": 3600.0,  # Every 1 hour
    },
    "balance-hidrico": {
        "task": "api.tasks.balance_tasks.calcular_balance_hidrico",
        "schedule": crontab(minute=10),
    },
    "calidad-agua": {
        "task": "api.tasks.quality_tasks.simular_calidad_agua",
        "schedule": crontab(minute=0, hour="*/4"),
    },
    "telemetria-agregar-fusion": {
        "task": "api.tasks.telemetry_tasks.agregar_fusionar_telemetria",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    # F8: monthly partitions for the coming months, and retention
    "particiones-mensuales": {
        "task": "api.tasks.particiones_tasks.mantener_particiones",
        "schedule": crontab(minute=20, hour=2),  # Daily at 2:20
    },
    "telemetria-limpieza-raw": {
        "task": "api.tasks.telemetry_tasks.limpiar_telemetria_raw",
        "schedule": crontab(minute=0, hour=3),  # Daily at 3:00 AM
    },
    "check-system-health": {
        "task": "observability.check_system_health",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
    "refrescar-vistas-bi": {
        "task": "api.tasks.bi_refresh_tasks.refrescar_vistas_bi",
        "schedule": crontab(minute=30),  # Every hour, minute 30
    },
    "vacuum-analyze-bi": {
        "task": "api.tasks.bi_maintenance_tasks.vacuum_analyze_bi",
        "schedule": crontab(hour=3, minute=0, day_of_week=0),  # Domingos 3AM
    },
    # F3: tasks with no answer from the worker (2× their limit) become errors
    "limpiar-tareas-colgadas": {
        "task": "api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas",
        "schedule": crontab(minute="*/5"),
    },
}

# AI tasks (queue `ml`): only if an ML worker is deployed. In production the ML worker is in the `ml` profile of
# docker-compose.prod.yml; without it, scheduling them would only pile up messages in Redis that nobody consumes.
ML_BEAT_TASKS = {
    "entrenar-nhits": {
        "task": "api.tasks.ai_tasks.entrenar_nhits",
        "schedule": crontab(minute=0, hour="*/6"),  # Every 6 hours
    },
    "detectar-anomalias-stumpy": {
        "task": "api.tasks.ai_tasks.detectar_anomalias_stumpy",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
}

if settings.ml_habilitado:
    celery_app.conf.beat_schedule.update(ML_BEAT_TASKS)

# F13: beat tasks go through every organization and run in system mode (no RLS) when they arrive without a context; the
# others run in the context of whoever enqueued them.
SYSTEM_TASKS = frozenset(t["task"] for t in (*celery_app.conf.beat_schedule.values(), *ML_BEAT_TASKS.values()))


def warm_up() -> dict[str, float]:
    """
    F24c (D-M2-7): pays at worker start-up what the first shutdown used to pay.

    In the check before M2, the "lectura" stage of the first shutdown on a freshly started
    worker took 26.6 s: importing WNTR drags in pandas, SciPy and Matplotlib (which also built
    its font cache in each container, D-M2-2), and the first simulation loaded the EPANET
    library. It runs in the main process, before the children are created (prefork): the
    children, and those that replace a child recycled by ``--max-tasks-per-child``, inherit
    the loaded modules. Returns the seconds of each stage; a failure here does not prevent
    the start.
    """
    import logging
    import tempfile
    import time

    timings: dict[str, float] = {}
    t = time.perf_counter()
    import matplotlib.font_manager  # noqa: F401  (font cache: in the image since F24c)
    import pandas  # noqa: F401
    import wntr
    from wntr.sim import EpanetSimulator

    import api.services.shutdown  # noqa: F401
    import api.tasks.scenarios  # noqa: F401

    timings["importar"] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=30.0)
    wn.add_junction("J", base_demand=0.001, elevation=0.0)
    wn.add_pipe("P", "R", "J", length=10.0, diameter=0.1, roughness=100.0)
    with tempfile.TemporaryDirectory(prefix="precalentar_") as d:
        EpanetSimulator(wn).run_sim(file_prefix=f"{d}/p")
    timings["epanet"] = round(time.perf_counter() - t, 2)
    logging.getLogger(__name__).info("[ARRANQUE] worker precalentado: %s", timings)
    return timings


@worker_init.connect
def _warm_up_worker(**_: object) -> None:
    if os.getenv("CELERY_PRECALENTAR", "1") != "1":
        return
    try:
        warm_up()
    except Exception:  # pragma: no cover - solo en arranques con el entorno roto
        import logging

        logging.getLogger(__name__).warning("No se pudo precalentar el worker", exc_info=True)
