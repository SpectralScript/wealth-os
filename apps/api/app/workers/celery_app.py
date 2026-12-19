from typing import Any

from celery import Celery
from celery.beat import BeatLazyFunc
from celery.schedules import crontab
from celery.signals import after_task_publish, beat_init

from app.core.config import get_settings
from app.core.signal_schedule import (
    AUCTION_SLOTS,
    CHECK_HOURS,
    CLOSE_MINUTES,
    RECOVERY_MINUTES,
    WEEKLY_HOURS,
    scheduled_slot,
)
from app.infrastructure.wealth_quant.market_directory_cache import MARKET_DIRECTORY_REFRESH_HOUR
from app.infrastructure.wealth_quant.market_intraday import INTRADAY_CHECKPOINTS
from app.infrastructure.wealth_quant.market_theme_indices import THEME_REFRESH_INTERVAL

settings = get_settings()
SIGNAL_QUEUE = f"{settings.celery_research_queue}.signals"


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
    task_routes={
        "wealth_os.resonance.recover": {"queue": SIGNAL_QUEUE},
        "wealth_os.resonance.dispatch": {"queue": SIGNAL_QUEUE},
        "wealth_os.resonance.close": {"queue": SIGNAL_QUEUE},
        "wealth_os.dividend.weekly": {"queue": SIGNAL_QUEUE},
    },
    task_ignore_result=True,
    task_reject_on_worker_lost=True,
    task_serializer="json",
    task_soft_time_limit=settings.celery_task_soft_time_limit_seconds,
    task_time_limit=settings.celery_task_time_limit_seconds,
    timezone="Asia/Shanghai",
    worker_prefetch_multiplier=1,
)
celery_app.conf.beat_schedule = {
    "update-dividend-history": {
        "task": "wealth_os.resonance.history",
        "schedule": crontab(hour="8,17-22", minute=35),
        "kwargs": {"kind": "dividend"},
        "options": {"queue": settings.celery_research_queue, "expires": 3300},
    },
    **{
        f"{family}-auction-check" + ("" if hour == min(AUCTION_SLOTS) else f"-{hour}"): {
            "task": "wealth_os.resonance.dispatch",
            "schedule": crontab(
                hour=hour,
                minute=minutes,
                day_of_week="mon-fri",
            ),
            "kwargs": {f"{family}_only": True, "slot": BeatLazyFunc(scheduled_slot, "auction")},
            "options": {"queue": SIGNAL_QUEUE, "expires": expires},
        }
        for family, expires in (("dividend", 90),)
        for hour, minutes in AUCTION_SLOTS.items()
    },
    "recover-resonance": {
        "kwargs": {"slot": BeatLazyFunc(scheduled_slot, "recovery")},
        "task": "wealth_os.resonance.recover",
        "schedule": crontab(hour="17-23,0-9", minute=RECOVERY_MINUTES),
        "options": {"queue": SIGNAL_QUEUE, "expires": 120},
    },
    "dividend-weekly": {
        "kwargs": {"slot": BeatLazyFunc(scheduled_slot, "weekly")},
        "task": "wealth_os.dividend.weekly",
        "schedule": crontab(hour=WEEKLY_HOURS, minute=CLOSE_MINUTES, day_of_week="mon-fri"),
        "options": {"queue": SIGNAL_QUEUE, "expires": 1200},
    },
    "update-resonance": {
        "kwargs": {"slot": BeatLazyFunc(scheduled_slot, "close")},
        "task": "wealth_os.resonance.dispatch",
        "schedule": crontab(hour=CHECK_HOURS, minute=CLOSE_MINUTES, day_of_week="mon-fri"),
        "options": {"queue": SIGNAL_QUEUE, "expires": 1200},
    },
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
    "refresh-factor-catalog": {
        "task": "wealth_os.market_monitor.factor_catalog",
        "schedule": crontab(minute="*/5"),
        "options": {"queue": settings.celery_research_queue, "expires": 300},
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
    "refresh-market-uptrend-evaluation": {
        "task": "wealth_os.market_monitor.refresh_uptrend_evaluation",
        "schedule": crontab(hour="17-23", minute="*/15", day_of_week="mon-fri"),
        "options": {"queue": settings.celery_research_queue, "expires": 600},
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


@beat_init.connect  # type: ignore[untyped-decorator]
def freeze_signal_calendar(sender: Any, **kwargs: Any) -> None:
    if sender.app is not celery_app:
        return
    from app.services.signal_journal import save_calendar

    save_calendar(sender.scheduler.schedule)


@after_task_publish.connect  # type: ignore[untyped-decorator]
def signal_enqueued(sender: str, body: Any, headers: Any, **kwargs: Any) -> None:
    if sender not in {
        "wealth_os.resonance.dispatch",
        "wealth_os.resonance.close",
        "wealth_os.dividend.weekly",
    } or not isinstance(body, (list, tuple)):
        return
    options = body[1]
    slot = options.get("slot")
    if not slot:
        return
    from app.core.time import now_china
    from app.services.signal_journal import record

    record(
        slot,
        options.get("identity"),
        status="enqueued",
        task_id=headers["id"],
        published=now_china().isoformat(),
        expires=headers.get("expires"),
    )
