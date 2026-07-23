from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import now_china
from app.models import StrategyHealthScanRun
from app.services.strategy_health_alerts import (
    deliver_due_strategy_health_alerts,
    schedule_strategy_health_alert,
)
from app.services.strategy_lifecycle import (
    HEALTH_POLICY_VERSION,
    run_scheduled_strategy_health_scan,
)


def run_strategy_health_scan_use_case(
    db: Session,
    *,
    scheduled_for: date,
    settings: Settings,
) -> None:
    try:
        scan_run = run_scheduled_strategy_health_scan(db, scheduled_for=scheduled_for)
        schedule_strategy_health_alert(db, scan_run=scan_run, settings=settings)
        db.commit()
    except Exception as exc:
        db.rollback()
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
        schedule_strategy_health_alert(db, scan_run=failed_scan_run, settings=settings)
        db.commit()
        raise


def deliver_strategy_health_alerts_use_case(
    db: Session,
    *,
    settings: Settings,
) -> None:
    deliver_due_strategy_health_alerts(db, settings=settings)
    db.commit()
