import logging

from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.models import StrategyHealthScanRun
from app.services.strategy_health_alerts import (
    deliver_due_strategy_health_alerts,
    schedule_strategy_health_alert,
)
from app.services.strategy_lifecycle import (
    HEALTH_POLICY_VERSION,
    run_scheduled_strategy_health_scan,
)
from app.workers.data_celery_app import data_celery_app

logger = logging.getLogger(__name__)


@data_celery_app.task(
    name="wealth_quant.strategy_health.scan",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def scan_strategy_version_health_task() -> None:
    scheduled_for = now_china().date()
    settings = get_settings()
    try:
        with SessionLocal() as db:
            scan_run = run_scheduled_strategy_health_scan(
                db,
                scheduled_for=scheduled_for,
            )
            schedule_strategy_health_alert(db, scan_run=scan_run, settings=settings)
            db.commit()
    except Exception as exc:
        with SessionLocal() as db:
            failed_scan_run = db.scalar(
                select(StrategyHealthScanRun).where(
                    StrategyHealthScanRun.policy_version == HEALTH_POLICY_VERSION,
                    StrategyHealthScanRun.scheduled_for == scheduled_for,
                )
            )
            if failed_scan_run is None:
                failed_scan_run = StrategyHealthScanRun(
                    policy_version=HEALTH_POLICY_VERSION,
                    scheduled_for=scheduled_for,
                    status="failed",
                )
                db.add(failed_scan_run)
            failed_scan_run.status = "failed"
            failed_scan_run.finished_at = now_china()
            failed_scan_run.error_message = str(exc)[:2000]
            db.flush()
            schedule_strategy_health_alert(
                db,
                scan_run=failed_scan_run,
                settings=settings,
            )
            db.commit()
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
        deliver_due_strategy_health_alerts(db, settings=settings)
        db.commit()


def _attempt_due_alert_delivery(*, settings: Settings) -> None:
    if not settings.strategy_health_alert_enabled:
        return
    try:
        with SessionLocal() as db:
            deliver_due_strategy_health_alerts(db, settings=settings)
            db.commit()
    except Exception:
        logger.exception("策略健康外部告警即时投递失败，将由重试任务继续处理。")
