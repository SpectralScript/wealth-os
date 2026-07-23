import logging

from app.application.strategy_health import (
    deliver_strategy_health_alerts_use_case,
    run_strategy_health_scan_use_case,
)
from app.core.config import Settings, get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


@data_celery_app.task(
    name="wealth_quant.strategy_health.scan",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def scan_strategy_version_health_task() -> None:
    settings = get_settings()
    try:
        with SessionLocal() as db:
            run_strategy_health_scan_use_case(
                db,
                scheduled_for=now_china().date(),
                settings=settings,
            )
    except Exception:
        _attempt_due_alert_delivery(settings=settings)
        raise
    _attempt_due_alert_delivery(settings=settings)


@data_celery_app.task(
    name="wealth_quant.strategy_health.alert_retry",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def retry_strategy_health_alerts_task() -> None:
    settings = get_settings()
    if not settings.strategy_health_alert_enabled:
        return
    with SessionLocal() as db:
        deliver_strategy_health_alerts_use_case(db, settings=settings)


def _attempt_due_alert_delivery(*, settings: Settings) -> None:
    if not settings.strategy_health_alert_enabled:
        return
    try:
        with SessionLocal() as db:
            deliver_strategy_health_alerts_use_case(db, settings=settings)
    except Exception:
        logger.exception("策略健康外部告警即时投递失败，将由重试任务继续处理。")
