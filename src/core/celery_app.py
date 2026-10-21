from celery import Celery
from celery.schedules import crontab
from core.config import settings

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
        'api.tasks.forecast_tasks',
        'api.tasks.scada_tasks',
        'api.tasks.observability_tasks',
        'api.tasks.bi_refresh_tasks',
        'api.tasks.bi_maintenance_tasks',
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
        # WNTR (thread-unsafe)
        'tasks.simulation_tasks.*': {'queue': 'simulacion'},
        'api.tasks.scenarios.*': {'queue': 'simulacion'},
        'api.tasks.quality_tasks.*': {'queue': 'simulacion'},
        'api.tasks.calibration.*': {'queue': 'simulacion'},
        'api.tasks.scada_tasks.*': {'queue': 'simulacion'},
        'api.tasks.redes_tasks.*': {'queue': 'simulacion'},
        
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
        'options': {'queue': 'simulacion'},  # Worker celery-sim (concurrency=1, thread-safe WNTR)
    },
    'entrenar-nhits': {
        'task': 'api.tasks.ai_tasks.entrenar_nhits',
        'schedule': crontab(minute=0, hour='*/6'),  # Cada 6 horas
        'options': {'queue': 'ml'},
    },
    'predecir-demanda-nhits': {
        'task': 'api.tasks.ai_tasks.predecir_demanda_nhits',
        'schedule': crontab(minute=20),  # Cada hora, tras la simulación horaria
        'options': {'queue': 'ml'},
    },
    'pronostico-red': {
        'task': 'api.tasks.forecast_tasks.generar_pronostico_red',
        'schedule': crontab(minute=45, hour='*/3'),  # Calendario: próximos 7 días
        'options': {'queue': 'simulacion'},
    },
    'detectar-anomalias-stumpy': {
        'task': 'api.tasks.ai_tasks.detectar_anomalias_stumpy',
        'schedule': crontab(minute='*/5'),  # Cada 5 minutos
        'options': {'queue': 'ml'},
    },
    'balance-hidrico': {
        'task': 'api.tasks.balance_tasks.calcular_balance_hidrico',
        'schedule': crontab(minute=10),
        'options': {'queue': 'general'},
    },
    'calidad-agua': {
        'task': 'api.tasks.quality_tasks.simular_calidad_agua',
        'schedule': crontab(minute=0, hour='*/4'),
        'options': {'queue': 'simulacion'},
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

celery_app.autodiscover_tasks(['tasks'])
