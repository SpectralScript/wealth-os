import logging

from app.application.corporate_actions import (
    CorporateActionProcessingError,
    process_corporate_actions_use_case,
    process_due_lifecycle_events_use_case,
)
from app.application.reviews import (
    LedgerSnapshotError,
    PerformanceRebuildError,
    capture_ledger_snapshot_use_case,
    query_active_portfolio_owners,
    rebuild_performance_daily_use_case,
)
from app.core.time import now_china
from app.db.session import SessionLocal
from app.schemas.corporate_action import CorporateActionProcessRequest
from app.schemas.review import LedgerSnapshotCapture, PerformanceDailyRebuild
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="wealth_quant.performance.rebuild_daily",
    acks_late=True,
)  # type: ignore[untyped-decorator]
def rebuild_daily_performance_task() -> None:
    performance_date = now_china().date()
    with SessionLocal() as db:
        try:
            process_due_lifecycle_events_use_case(db, as_of=performance_date)
        except Exception:
            db.rollback()
            logger.exception("日终兜底处理证券身份事件失败。")
        portfolio_rows = query_active_portfolio_owners(db)

    for portfolio_id, user_id in portfolio_rows:
        with SessionLocal() as db:
            try:
                process_corporate_actions_use_case(
                    db,
                    user_id=user_id,
                    portfolio_id=portfolio_id,
                    payload=CorporateActionProcessRequest(as_of=performance_date),
                )
                capture_ledger_snapshot_use_case(
                    db,
                    user_id=user_id,
                    payload=LedgerSnapshotCapture(
                        portfolio_id=portfolio_id,
                        snapshot_date=performance_date,
                    ),
                )
                rebuild_performance_daily_use_case(
                    db,
                    user_id=user_id,
                    payload=PerformanceDailyRebuild(
                        portfolio_id=portfolio_id,
                        performance_date=performance_date,
                    ),
                )
            except (
                CorporateActionProcessingError,
                LedgerSnapshotError,
                PerformanceRebuildError,
            ) as exc:
                db.rollback()
                logger.info(
                    "组合 %s 暂不能生成 %s 日度绩效：%s",
                    portfolio_id,
                    performance_date.isoformat(),
                    exc,
                )
            except Exception:
                db.rollback()
                logger.exception("组合 %s 自动日度绩效重建失败。", portfolio_id)
