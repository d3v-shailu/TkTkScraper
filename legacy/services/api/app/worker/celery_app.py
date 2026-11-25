from celery import Celery
from app.core.config import settings

celery = Celery(
    "tiktokuploader",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)
celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
celery.autodiscover_tasks([
    "app.worker",
    "app.worker.tasks",
])
