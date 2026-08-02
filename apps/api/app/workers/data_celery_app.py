from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_ready

from app.core.config import get_settings
from app.observability import (
    configure_structured_logging,
    start_data_metrics_server,
)

settings = get_settings()
configure_structured_logging()


def build_data_beat_schedule(
    *,
    queue: str,
) -> dict[str, dict[str, object]]:
    return {
        "drain-data-platform-tasks": {
            "task": "wealth_quant.data_platform.execute_tasks",
            "schedule": 5.0,
            "options": {"queue": queue},
        },
        "publish-data-platform-outbox": {
            "task": "wealth_quant.data_platform.publish_outbox",
            "schedule": 5.0,
            "options": {"queue": queue},
        },
        "evaluate-data-platform-automations": {
            "task": "wealth_quant.data_platform.evaluate_automations",
            "schedule": crontab(minute="*"),
            "options": {"queue": queue},
        },
        "check-data-platform-source-health": {
            "task": "wealth_quant.data_platform.check_source_health",
            "schedule": crontab(minute="*"),
            "options": {"queue": queue},
        },
        "release-data-platform-retries": {
            "task": "wealth_quant.data_platform.release_retries",
            "schedule": crontab(minute="*"),
            "options": {"queue": queue},
        },
        "reclaim-data-platform-expired-attempts": {
            "task": "wealth_quant.data_platform.reclaim_expired_attempts",
            "schedule": crontab(minute="*/5"),
            "options": {"queue": queue},
        },
    }


data_celery_app = Celery(
    "wealth_quant_data",
    broker=settings.redis_url,
    include=["app.workers.data_platform_tasks"],
)
data_celery_app.conf.update(
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    enable_utc=True,
    result_backend=None,
    task_acks_late=True,
    task_default_queue=settings.celery_data_queue,
    task_ignore_result=True,
    task_reject_on_worker_lost=True,
    task_serializer="json",
    task_soft_time_limit=settings.celery_task_soft_time_limit_seconds,
    task_time_limit=settings.celery_task_time_limit_seconds,
    timezone="Asia/Shanghai",
    worker_prefetch_multiplier=1,
)
data_celery_app.conf.beat_schedule = build_data_beat_schedule(
    queue=settings.celery_data_queue,
)


@worker_ready.connect  # type: ignore[untyped-decorator]
def start_worker_metrics(**_kwargs: object) -> None:
    start_data_metrics_server(settings.data_metrics_port)
