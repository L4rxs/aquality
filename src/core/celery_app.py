# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Aplicación Celery de Aquality.

F3 (Celery robusto):
- ``task_acks_late`` + ``task_reject_on_worker_lost``: si un worker muere a
  mitad de una tarea, el mensaje vuelve a la cola y se reintenta en vez de
  perderse. ``core.tareas.TareaRastreada`` (base de todas las tareas) limita
  las reentregas y deja el error explícito si se agotan.
- Límites de tiempo POR TAREA en ``LIMITES`` (blando, duro). El blando lanza
  SoftTimeLimitExceeded dentro de la tarea, que la marca como error.
- ``task_routes`` es la única fuente de verdad de las colas: ni los
  decoradores, ni ``send_task``, ni el beat indican ``queue=``.
- La limpieza periódica (``limpiar_tareas_colgadas``) marca ``error`` en lo
  que lleve más del doble de su límite en pendiente o ejecutando.
"""

import os

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_init

from core.config import settings

# Colas WNTR (Semana 1, R5). Ambas con concurrency=1 por worker, pero en
# workers distintos: una simulacion pedida en vivo (escenario, telecontrol,
# carga de red, calibracion, simulacion manual) no espera detras del beat
# horario ni de la calidad del agua.
QUEUE_SIM_INTERACTIVA = "simulacion_interactiva"
QUEUE_SIM_BATCH = "simulacion_batch"
# Semana 3: auditoría de proyectos en cola propia (no compite con la operación)
QUEUE_AUDITORIA = "auditoria"
QUEUE_GENERAL = "general"
QUEUE_ML = "ml"

# ─── Límites de tiempo por tarea: (blando, duro) en segundos ────────────────
LIMITE_POR_DEFECTO = (270, 300)
LIMITES = {
    # Simulación WNTR
    "tasks.simulation_tasks.simulate_red_task": (240, 300),
    "tasks.simulation_tasks.simular_red_interactiva": (240, 300),
    "tasks.simulation_tasks.simulate_all_redes_task": (100, 120),  # solo encola
    "api.tasks.quality_tasks.simular_calidad_agua": (270, 300),
    "api.tasks.confianza_tasks.recalcular_confianza_task": (270, 300),
    # Interactivas
    "api.tasks.scenarios.run_scenario_simulation": (270, 300),
    # F4: dos simulaciones de la red completa (v9, 1592 nodos: unos 2 s)
    "api.tasks.scenarios.analizar_cierre": (170, 180),
    # E0m: red completa con y sin la falla, hasta 95 h
    "api.tasks.contingency_tasks.analyze_contingency": (170, 180),
    # F12: modelo a la hora de la visita + Monte Carlo (30 muestras) a esa hora
    "api.tasks.visitas_tasks.simular_plan_visita": (170, 180),
    "api.tasks.calibration.run_calibration_pipeline": (270, 300),
    "api.tasks.scada_tasks.simular_antes_de_operar": (120, 180),
    "api.tasks.redes_tasks.run_red_upload_pipeline": (270, 300),
    # F27 paso 0A: informe previo de una importación (lectura, diagnóstico y simulación de prueba)
    "api.tasks.redes_tasks.analizar_importacion": (270, 300),
    # Auditoría de proyectos (EPS 72 h + incendio)
    "api.tasks.auditoria_tasks.ejecutar_auditoria_task": (1700, 1800),
    # General
    "api.tasks.report_tasks.generar_pdf_semanal": (270, 300),
    "api.tasks.balance_tasks.calcular_balance_hidrico": (270, 300),
    "api.tasks.telemetry_tasks.agregar_fusionar_telemetria": (240, 270),  # cada 5 min
    "api.tasks.telemetry_tasks.limpiar_telemetria_raw": (270, 300),
    # F8: crear particiones futuras y aplicar la retención
    "api.tasks.particiones_tasks.mantener_particiones": (270, 300),
    "api.tasks.bi_refresh_tasks.refrescar_vistas_bi": (270, 300),
    "api.tasks.bi_maintenance_tasks.vacuum_analyze_bi": (270, 300),
    "api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas": (50, 60),
    "observability.check_system_health": (50, 60),
    # IA (solo con el worker del perfil `ml`)
    "api.tasks.ai_tasks.entrenar_nhits": (270, 300),
    "api.tasks.ai_tasks.detectar_anomalias_stumpy": (240, 270),  # cada 5 min
}


def limite_tarea(nombre: str) -> int:
    """Límite duro (s) de una tarea; la limpieza usa el doble."""
    return LIMITES.get(nombre, LIMITE_POR_DEFECTO)[1]


# ─── Rutas: única fuente de verdad de las colas ─────────────────────────────
TASK_ROUTES = {
    # WNTR — periódicas (beat)
    "tasks.simulation_tasks.simulate_red_task": {"queue": QUEUE_SIM_BATCH},
    "tasks.simulation_tasks.simulate_all_redes_task": {"queue": QUEUE_SIM_BATCH},
    "api.tasks.quality_tasks.*": {"queue": QUEUE_SIM_BATCH},
    "api.tasks.confianza_tasks.*": {"queue": QUEUE_SIM_BATCH},
    "api.tasks.auditoria_tasks.*": {"queue": QUEUE_AUDITORIA},
    # WNTR — interactivas (disparadas por un usuario)
    "tasks.simulation_tasks.simular_red_interactiva": {"queue": QUEUE_SIM_INTERACTIVA},
    "api.tasks.scenarios.*": {"queue": QUEUE_SIM_INTERACTIVA},
    "api.tasks.contingency_tasks.*": {"queue": QUEUE_SIM_INTERACTIVA},
    "api.tasks.visitas_tasks.*": {"queue": QUEUE_SIM_INTERACTIVA},
    "api.tasks.calibration.*": {"queue": QUEUE_SIM_INTERACTIVA},
    "api.tasks.scada_tasks.*": {"queue": QUEUE_SIM_INTERACTIVA},
    "api.tasks.redes_tasks.*": {"queue": QUEUE_SIM_INTERACTIVA},
    # ML (worker del perfil `ml`)
    "api.tasks.ai_tasks.*": {"queue": QUEUE_ML},
    # General
    "api.tasks.balance_tasks.*": {"queue": QUEUE_GENERAL},
    "api.tasks.telemetry_tasks.*": {"queue": QUEUE_GENERAL},
    "api.tasks.report_tasks.*": {"queue": QUEUE_GENERAL},
    "api.tasks.bi_refresh_tasks.*": {"queue": QUEUE_GENERAL},
    "api.tasks.bi_maintenance_tasks.*": {"queue": QUEUE_GENERAL},
    "api.tasks.mantenimiento_tasks.*": {"queue": QUEUE_GENERAL},
    "api.tasks.particiones_tasks.*": {"queue": QUEUE_GENERAL},
    "observability.*": {"queue": QUEUE_GENERAL},
}

celery_app = Celery(
    "aquality",
    broker=settings.redis_url,
    backend=settings.redis_url,
    task_cls="core.tareas:TareaRastreada",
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

_MAX_LIMITE = max(duro for _, duro in LIMITES.values())

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Bogota",
    enable_utc=True,
    task_track_started=True,
    # Un worker caído no pierde la tarea: el mensaje se confirma al terminar
    # y vuelve a la cola si el proceso que la ejecutaba muere.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Límite por defecto; cada tarea tiene el suyo en LIMITES (task_annotations)
    task_soft_time_limit=LIMITE_POR_DEFECTO[0],
    task_time_limit=LIMITE_POR_DEFECTO[1],
    task_annotations={
        nombre: {"soft_time_limit": blando, "time_limit": duro} for nombre, (blando, duro) in LIMITES.items()
    },
    result_expires=int(os.getenv("CELERY_RESULT_EXPIRES_S", str(3 * 24 * 3600))),
    # Redis reentrega un mensaje sin confirmar pasado este tiempo (worker
    # muerto del todo). Debe superar la tarea más larga; va después de la
    # limpieza (2× el límite), así el registro ya está en error cuando se
    # reintenta.
    broker_transport_options={
        "visibility_timeout": int(os.getenv("CELERY_VISIBILITY_TIMEOUT_S", str(2 * _MAX_LIMITE + 600))),
    },
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    # Eventos para Flower y su endpoint de métricas de Prometheus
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
        "schedule": crontab(minute="*/5"),  # Cada 5 minutos
    },
    # F8: particiones mensuales de los próximos meses y retención
    "particiones-mensuales": {
        "task": "api.tasks.particiones_tasks.mantener_particiones",
        "schedule": crontab(minute=20, hour=2),  # Diario a las 2:20
    },
    "telemetria-limpieza-raw": {
        "task": "api.tasks.telemetry_tasks.limpiar_telemetria_raw",
        "schedule": crontab(minute=0, hour=3),  # Diario a las 3:00 AM
    },
    "check-system-health": {
        "task": "observability.check_system_health",
        "schedule": crontab(minute="*/5"),  # Cada 5 minutos
    },
    "refrescar-vistas-bi": {
        "task": "api.tasks.bi_refresh_tasks.refrescar_vistas_bi",
        "schedule": crontab(minute=30),  # Cada hora, minuto 30
    },
    "vacuum-analyze-bi": {
        "task": "api.tasks.bi_maintenance_tasks.vacuum_analyze_bi",
        "schedule": crontab(hour=3, minute=0, day_of_week=0),  # Domingos 3AM
    },
    # F3: tareas sin respuesta del worker (2× su límite) pasan a error
    "limpiar-tareas-colgadas": {
        "task": "api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas",
        "schedule": crontab(minute="*/5"),
    },
}

# Tareas de IA (cola `ml`): solo si hay un worker ML desplegado. En producción el
# worker ML va en el perfil `ml` de docker-compose.prod.yml; sin él, programarlas
# solo acumularía mensajes en Redis que nadie consume.
TAREAS_BEAT_ML = {
    "entrenar-nhits": {
        "task": "api.tasks.ai_tasks.entrenar_nhits",
        "schedule": crontab(minute=0, hour="*/6"),  # Cada 6 horas
    },
    "detectar-anomalias-stumpy": {
        "task": "api.tasks.ai_tasks.detectar_anomalias_stumpy",
        "schedule": crontab(minute="*/5"),  # Cada 5 minutos
    },
}

if settings.ml_habilitado:
    celery_app.conf.beat_schedule.update(TAREAS_BEAT_ML)

# F13: las tareas del beat recorren todas las organizaciones y corren en modo sistema
# (sin RLS) cuando llegan sin contexto; las demás, en el de quien las encoló.
TAREAS_SISTEMA = frozenset(t["task"] for t in (*celery_app.conf.beat_schedule.values(), *TAREAS_BEAT_ML.values()))


def precalentar() -> dict[str, float]:
    """
    F24c (D-M2-7): paga en el arranque del worker lo que antes pagaba el primer cierre.

    En la verificación previa a M2, la "lectura" del primer cierre en un worker recién
    arrancado tardó 26,6 s: importar WNTR arrastra pandas, SciPy y Matplotlib (que
    además generaba su caché de fuentes en cada contenedor, D-M2-2), y la primera
    simulación cargaba la biblioteca de EPANET. Se hace en el proceso principal, antes
    de crear los hijos (prefork): los hijos, y los que reemplazan a un hijo reciclado
    por ``--max-tasks-per-child``, heredan los módulos ya cargados. Devuelve los
    segundos de cada etapa; un fallo aquí no impide arrancar.
    """
    import logging
    import tempfile
    import time

    tiempos: dict[str, float] = {}
    t = time.perf_counter()
    import matplotlib.font_manager  # noqa: F401  (caché de fuentes: en la imagen desde F24c)
    import pandas  # noqa: F401
    import wntr
    from wntr.sim import EpanetSimulator

    import api.services.cierre  # noqa: F401
    import api.tasks.scenarios  # noqa: F401

    tiempos["importar"] = round(time.perf_counter() - t, 2)
    t = time.perf_counter()
    wn = wntr.network.WaterNetworkModel()
    wn.add_reservoir("R", base_head=30.0)
    wn.add_junction("J", base_demand=0.001, elevation=0.0)
    wn.add_pipe("P", "R", "J", length=10.0, diameter=0.1, roughness=100.0)
    with tempfile.TemporaryDirectory(prefix="precalentar_") as d:
        EpanetSimulator(wn).run_sim(file_prefix=f"{d}/p")
    tiempos["epanet"] = round(time.perf_counter() - t, 2)
    logging.getLogger(__name__).info("[ARRANQUE] worker precalentado: %s", tiempos)
    return tiempos


@worker_init.connect
def _precalentar_worker(**_: object) -> None:
    if os.getenv("CELERY_PRECALENTAR", "1") != "1":
        return
    try:
        precalentar()
    except Exception:  # pragma: no cover - solo en arranques con el entorno roto
        import logging

        logging.getLogger(__name__).warning("No se pudo precalentar el worker", exc_info=True)
