"""Celery application configured for high-throughput multi-threaded workers."""

from celery import Celery

from app.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "conversational_analyst",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    # Reliability & heavy-traffic fairness settings
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    worker_concurrency=_settings.worker_threads,
    task_soft_time_limit=20,
    task_time_limit=30,
    result_expires=max(300, _settings.idempotency_ttl_seconds),
)
