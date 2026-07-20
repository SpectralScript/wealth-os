import logging

from sqlalchemy import select

from app.core.time import now_china
from app.db.session import SessionLocal
from app.models import Portfolio
from app.services.corporate_actions import (
    CorporateActionProcessingError,
    process_portfolio_corporate_actions,
)
from app.services.instrument_lifecycle import (
    process_due_instrument_lifecycle_events,
)
from app.services.ledger_snapshots import (
    LedgerSnapshotError,
    capture_portfolio_ledger_snapshot,
)
from app.services.reviews import PerformanceRebuildError, rebuild_daily_performance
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
            process_due_instrument_lifecycle_events(
                db,
                as_of=performance_date,
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("日终兜底处理证券身份事件失败。")
        portfolio_rows = list(
            db.execute(
                select(Portfolio.id, Portfolio.user_id)
                .where(Portfolio.status == "active")
                .order_by(Portfolio.id)
            )
        )
    for portfolio_id, user_id in portfolio_rows:
        with SessionLocal() as db:
            try:
                process_portfolio_corporate_actions(
                    db,
                    user_id=user_id,
                    portfolio_id=portfolio_id,
                    as_of=performance_date,
                )
                db.commit()
                capture_portfolio_ledger_snapshot(
                    db,
                    user_id=user_id,
                    portfolio_id=portfolio_id,
                    snapshot_date=performance_date,
                )
                db.commit()
                rebuild_daily_performance(
                    db,
                    user_id=user_id,
                    portfolio_id=portfolio_id,
                    performance_date=performance_date,
                )
                db.commit()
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
                logger.exception(
                    "组合 %s 自动日度绩效重建失败。",
                    portfolio_id,
                )
