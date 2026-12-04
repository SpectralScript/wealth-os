from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings
from app.infrastructure.wealth_quant.market_directory_cache import MARKET_DIRECTORY_REFRESH_HOUR
from app.infrastructure.wealth_quant.market_intraday import INTRADAY_CHECKPOINTS
from app.infrastructure.wealth_quant.market_theme_indices import THEME_REFRESH_INTERVAL

settings = get_settings()

celery_app = Celery(
    "wealth_os_quant",
    broker=settings.redis_url,
    include=[
        "app.workers.performance_tasks",
        "app.workers.market_monitor_tasks",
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
    **{
        f"record-market-intraday-{slot:%H%M}": {
            "task": "wealth_os.market_monitor.record_intraday",
            "schedule": crontab(hour=slot.hour, minute=slot.minute, day_of_week="mon-fri"),
            "options": {"queue": settings.celery_research_queue, "expires": 55},
        }
        for slot in INTRADAY_CHECKPOINTS
    },
    "record-market-close-state": {
        "task": "wealth_os.market_monitor.record_close_state",
        "schedule": crontab(hour="17-18", minute="5,20,35,50", day_of_week="mon-fri"),
        "options": {"queue": settings.celery_research_queue, "expires": 900},
    },
    "refresh-factor-previews": {
        "task": "wealth_os.market_monitor.refresh_factor_previews",
        "schedule": crontab(hour="17-23,0", minute="*/10"),
        "options": {"queue": settings.celery_research_queue, "expires": 600},
    },
    "refresh-factor-close-inputs": {
        "task": "wealth_os.market_monitor.refresh_factor_close_inputs",
        "schedule": crontab(hour="17-23,0", minute="*/2"),
        "options": {"queue": settings.celery_research_queue, "expires": 120},
    },
    "refresh-market-anomalies": {
        "task": "wealth_os.market_monitor.refresh_anomalies",
        "schedule": crontab(hour="17-23", minute="*", day_of_week="mon-fri"),
        "options": {"queue": settings.celery_research_queue, "expires": 60},
    },
    "refresh-market-stock-clusters": {
        "task": "wealth_os.market_monitor.refresh_stock_clusters",
        "schedule": crontab(hour="17-23", minute="15,45", day_of_week="mon-fri"),
        "options": {"queue": settings.celery_research_queue, "expires": 600},
    },
    "refresh-market-directories": {
        "task": "wealth_os.market_monitor.refresh_directories",
        "schedule": crontab(hour=MARKET_DIRECTORY_REFRESH_HOUR, minute=0),
        "options": {"queue": settings.celery_research_queue, "expires": 3_600},
    },
    "refresh-market-structure": {
        "task": "wealth_os.market_monitor.refresh_structure",
        "schedule": THEME_REFRESH_INTERVAL,
        "options": {"queue": settings.celery_research_queue, "expires": THEME_REFRESH_INTERVAL},
    },
    "recover-stale-quant-jobs": {
        "task": "wealth_os.quant.recover_stale",
        "schedule": 60.0,
    },
}
