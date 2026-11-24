from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "wealth_os_quant",
    broker=settings.redis_url,
    include=[
        "app.workers.performance_tasks",
        "app.workers.quant_tasks",
        "app.workers.program_run_tasks",
    ],
)
celery_app.conf.update(
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    enable_utc=True,
    result_backend=None,
    task_acks_late=True,
    task_default_queue=settings.celery_research_queue,
    task_ignore_result=True,
    task_reject_on_worker_lost=True,
    task_serializer="json",
    task_soft_time_limit=settings.celery_task_soft_time_limit_seconds,
    task_time_limit=settings.celery_task_time_limit_seconds,
    timezone="Asia/Shanghai",
    worker_prefetch_multiplier=1,
)
celery_app.conf.beat_schedule = {
    "schedule-program-runs": {"task": "wealth_os.program_run.schedule", "schedule": 30.0},
    "maintain-program-runs": {"task": "wealth_os.program_run.maintain", "schedule": 10.0},
    "rebuild-daily-performance": {
        "task": "wealth_quant.performance.rebuild_daily",
        "schedule": crontab(hour=20, minute=30),
        "options": {"queue": settings.celery_research_queue},
    },
    "recover-stale-quant-jobs": {
        "task": "wealth_os.quant.recover_stale",
        "schedule": 60.0,
    },
}
