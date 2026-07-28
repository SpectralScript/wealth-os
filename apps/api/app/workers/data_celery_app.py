from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()


def build_data_beat_schedule(
    *,
    fx_auto_sync_enabled: bool,
    instrument_master_auto_sync_enabled: bool,
    trading_status_auto_sync_enabled: bool,
    queue: str,
    strategy_health_scan_enabled: bool = True,
    strategy_health_scan_hour: int = 7,
    strategy_health_scan_minute: int = 30,
    document_archive_enabled: bool = False,
) -> dict[str, dict[str, object]]:
    schedule: dict[str, dict[str, object]] = {
        "dispatch-data-pipeline-outbox": {
            "task": "wealth_quant.data.dispatch_outbox",
            "schedule": crontab(minute="*"),
            "options": {"queue": queue},
        },
        "apply-instrument-lifecycle-events": {
            "task": "wealth_quant.market.apply_instrument_lifecycle_events",
            "schedule": crontab(
                day_of_week="monday-friday",
                hour=6,
                minute=35,
            ),
            "options": {"queue": queue},
        }
    }
    if fx_auto_sync_enabled:
        schedule["sync-federal-reserve-h10-fx"] = {
            "task": "wealth_quant.fx.sync_fred_h10",
            "schedule": crontab(day_of_week="tuesday", hour=8, minute=30),
            "options": {"queue": queue},
        }
    if instrument_master_auto_sync_enabled:
        schedule["sync-cn-a-instrument-master"] = {
            "task": "wealth_quant.market.sync_cn_a_instrument_master",
            "schedule": crontab(
                day_of_week="monday-friday",
                hour=6,
                minute=30,
            ),
            "options": {"queue": queue},
        }
    if trading_status_auto_sync_enabled:
        for code, hour, minute in (
            ("preopen-0845", 8, 45),
            ("preopen-0920", 9, 20),
            ("midday-1250", 12, 50),
        ):
            schedule[f"sync-cn-a-trading-statuses-{code}"] = {
                "task": "wealth_quant.market.sync_cn_a_trading_statuses",
                "schedule": crontab(
                    day_of_week="monday-friday",
                    hour=hour,
                    minute=minute,
                ),
                "options": {"queue": queue},
            }
    if strategy_health_scan_enabled:
        schedule["scan-strategy-version-health"] = {
            "task": "wealth_quant.strategy_health.scan",
            "schedule": crontab(
                hour=strategy_health_scan_hour,
                minute=strategy_health_scan_minute,
            ),
            "options": {"queue": queue},
        }
        schedule["retry-strategy-health-alerts"] = {
            "task": "wealth_quant.strategy_health.alert_retry",
            "schedule": crontab(minute="*/5"),
            "options": {"queue": queue},
        }
    if document_archive_enabled:
        schedule["archive-research-source-documents"] = {
            "task": "wealth_quant.research.archive_source_documents",
            "schedule": crontab(minute="*/5"),
            "options": {"queue": queue},
        }
    return schedule


data_celery_app = Celery(
    "wealth_quant_data",
    broker=settings.redis_url,
    include=[
        "app.workers.document_archive_tasks",
        "app.workers.data_product_tasks",
        "app.workers.fx_tasks",
        "app.workers.instrument_lifecycle_tasks",
        "app.workers.instrument_master_tasks",
        "app.workers.strategy_health_tasks",
        "app.workers.trading_status_tasks",
    ],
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
    fx_auto_sync_enabled=settings.fx_auto_sync_enabled,
    instrument_master_auto_sync_enabled=settings.instrument_master_auto_sync_enabled,
    trading_status_auto_sync_enabled=settings.trading_status_auto_sync_enabled,
    queue=settings.celery_data_queue,
    strategy_health_scan_enabled=settings.strategy_health_scan_enabled,
    strategy_health_scan_hour=settings.strategy_health_scan_hour,
    strategy_health_scan_minute=settings.strategy_health_scan_minute,
    document_archive_enabled=settings.document_archive_enabled,
)
