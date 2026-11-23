from celery import Celery
from celery.schedules import crontab
from core.config import settings

# Colas WNTR (Semana 1, R5). Ambas con concurrency=1 por worker, pero en
# workers distintos: una simulacion pedida en vivo (escenario, telecontrol,
# carga de red, calibracion, simulacion manual) no espera detras del beat
# horario ni de la calidad del agua.
QUEUE_SIM_INTERACTIVA = 'simulacion_interactiva'
QUEUE_SIM_BATCH = 'simulacion_batch'
# Semana 3: auditoría de proyectos en cola propia (no compite con la operación)
QUEUE_AUDITORIA = 'auditoria'

celery_app = Celery(
    'bluemetrics',
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        'tasks.simulation_tasks',
        'api.tasks.calibration',
        'api.tasks.scenarios',
        'api.tasks.ai_tasks',
        'api.tasks.balance_tasks',
        'api.tasks.quality_tasks',
        'api.tasks.report_tasks',
        'api.tasks.telemetry_tasks',
        'api.tasks.redes_tasks',
        'api.tasks.scada_tasks',
        'api.tasks.observability_tasks',
        'api.tasks.bi_refresh_tasks',
        'api.tasks.bi_maintenance_tasks',
        'api.tasks.confianza_tasks',
        'api.tasks.auditoria_tasks',
    ]
)

celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='America/Bogota',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes max per simulation
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    task_routes={
        # WNTR — periodicas (beat)
        'tasks.simulation_tasks.*': {'queue': QUEUE_SIM_BATCH},
        'api.tasks.quality_tasks.*': {'queue': QUEUE_SIM_BATCH},
        'api.tasks.confianza_tasks.*': {'queue': QUEUE_SIM_BATCH},
        'api.tasks.auditoria_tasks.*': {'queue': QUEUE_AUDITORIA},
        # WNTR — interactivas (disparadas por un usuario)
        'api.tasks.scenarios.*': {'queue': QUEUE_SIM_INTERACTIVA},
        'api.tasks.calibration.*': {'queue': QUEUE_SIM_INTERACTIVA},
        'api.tasks.scada_tasks.*': {'queue': QUEUE_SIM_INTERACTIVA},
        'api.tasks.redes_tasks.*': {'queue': QUEUE_SIM_INTERACTIVA},
        
        # ML
        'api.tasks.ai_tasks.*': {'queue': 'ml'},
        
        # General
        'api.tasks.balance_tasks.*': {'queue': 'general'},
        'api.tasks.telemetry_tasks.*': {'queue': 'general'},
        'api.tasks.report_tasks.*': {'queue': 'general'},
        'api.tasks.bi_refresh_tasks.*': {'queue': 'general'},
        'api.tasks.bi_maintenance_tasks.*': {'queue': 'general'},
        'observability.*': {'queue': 'general'},
    },
)

celery_app.conf.beat_schedule = {
    'simulate-every-hour': {
        'task': 'tasks.simulation_tasks.simulate_all_municipios_task',
        'schedule': 3600.0,  # Every 1 hour
        'options': {'queue': QUEUE_SIM_BATCH},  # Worker WNTR batch (concurrency=1)
    },
    'balance-hidrico': {
        'task': 'api.tasks.balance_tasks.calcular_balance_hidrico',
        'schedule': crontab(minute=10),
        'options': {'queue': 'general'},
    },
    'calidad-agua': {
        'task': 'api.tasks.quality_tasks.simular_calidad_agua',
        'schedule': crontab(minute=0, hour='*/4'),
        'options': {'queue': QUEUE_SIM_BATCH},
    },
    'telemetria-agregar-fusion': {
        'task': 'api.tasks.telemetry_tasks.agregar_fusionar_telemetria',
        'schedule': crontab(minute='*/5'),  # Cada 5 minutos
        'options': {'queue': 'general'},  # NUNCA 'simulacion'
    },
    'telemetria-limpieza-raw': {
        'task': 'api.tasks.telemetry_tasks.limpiar_telemetria_raw',
        'schedule': crontab(minute=0, hour=3),  # Diario a las 3:00 AM
        'options': {'queue': 'general'},
    },
    'check-system-health': {
        'task': 'observability.check_system_health',
        'schedule': crontab(minute='*/5'),  # Cada 5 minutos
        'options': {'queue': 'general'},
    },
    'refrescar-vistas-bi': {
        'task': 'api.tasks.bi_refresh_tasks.refrescar_vistas_bi',
        'schedule': crontab(minute=30),  # Cada hora, minuto 30
        'options': {'queue': 'general'},
    },
    'vacuum-analyze-bi': {
        'task': 'api.tasks.bi_maintenance_tasks.vacuum_analyze_bi',
        'schedule': crontab(hour=3, minute=0, day_of_week=0),  # Domingos 3AM
        'options': {'queue': 'general'},
    },
}

# Tareas de IA (cola `ml`): solo si hay un worker ML desplegado. En producción el
# worker ML va en el perfil `ml` de docker-compose.prod.yml; sin él, programarlas
# solo acumularía mensajes en Redis que nadie consume.
TAREAS_BEAT_ML = {
    'entrenar-nhits': {
        'task': 'api.tasks.ai_tasks.entrenar_nhits',
        'schedule': crontab(minute=0, hour='*/6'),  # Cada 6 horas
        'options': {'queue': 'ml'},
    },
    'detectar-anomalias-stumpy': {
        'task': 'api.tasks.ai_tasks.detectar_anomalias_stumpy',
        'schedule': crontab(minute='*/5'),  # Cada 5 minutos
        'options': {'queue': 'ml'},
    },
}

if settings.ml_habilitado:
    celery_app.conf.beat_schedule.update(TAREAS_BEAT_ML)

celery_app.autodiscover_tasks(['tasks'])
