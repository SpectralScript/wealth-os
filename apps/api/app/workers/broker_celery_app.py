from celery import Celery

from app.core.config import get_settings

settings = get_settings()

broker_celery_app = Celery(
    "wealth_quant_broker",
    broker=settings.redis_url,
    include=["app.workers.broker_tasks"],
)
broker_celery_app.conf.update(
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    enable_utc=True,
    result_backend=None,
    task_acks_late=True,
    task_default_queue=settings.celery_broker_queue,
    task_ignore_result=True,
    task_reject_on_worker_lost=True,
    task_serializer="json",
    timezone="Asia/Shanghai",
    worker_prefetch_multiplier=1,
)
broker_celery_app.conf.beat_schedule = {
    "reconcile-due-broker-accounts": {
        "task": "wealth_quant.broker.reconcile_due",
        "schedule": float(settings.broker_reconciliation_scan_interval_seconds),
        "options": {"queue": settings.celery_broker_queue},
    },
    "process-due-broker-fx-submissions": {
        "task": "wealth_quant.broker.process_fx_submissions",
        "schedule": float(settings.broker_fx_scan_interval_seconds),
        "options": {"queue": settings.celery_broker_queue},
    },
}
