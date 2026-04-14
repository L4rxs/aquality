from celery import Celery
from core.config import settings

celery_app = Celery(
    "bluemetrics_worker",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

# Actualizar configuración de Celery
celery_app.conf.update(
    task_track_started=True,
    task_serializer='json',
    accept_content=['json'],  
    result_serializer='json',
    timezone='America/Bogota',
    enable_utc=True,
)

# Descubrimiento automático de tareas para Phase 2
celery_app.autodiscover_tasks(["tasks"])
