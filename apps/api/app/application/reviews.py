from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Portfolio
from app.schemas.review import (
    DailyReviewCreate,
    DailyReviewRead,
    LedgerSnapshotCapture,
    LedgerSnapshotRead,
    MistakeReviewCreate,
    MistakeReviewRead,
    MonthlyReviewGenerate,
    MonthlyReviewRead,
    PerformanceAnalyticsRead,
    PerformanceDailyRead,
    PerformanceDailyRebuild,
    ReviewOverviewRead,
    TradeReviewCreate,
    TradeReviewRead,
)
from app.services.ledger_snapshots import (
    LedgerSnapshotError,
    capture_portfolio_ledger_snapshot,
    list_portfolio_ledger_snapshots,
)
from app.services.reviews import (
    PerformanceRebuildError,
    aggregate_monthly_review,
    build_performance_analytics,
    build_review_overview,
    create_mistake_review,
    create_or_update_daily_review,
    create_or_update_trade_review,
    list_daily_reviews,
    list_mistake_reviews,
    list_monthly_reviews,
    list_performance_daily,
    list_trade_reviews,
    rebuild_daily_performance,
)

__all__ = ["LedgerSnapshotError", "PerformanceRebuildError"]


def query_active_portfolio_owners(db: Session) -> list[tuple[str, str]]:
    return list(
        db.execute(
            select(Portfolio.id, Portfolio.user_id)
            .where(Portfolio.status == "active")
            .order_by(Portfolio.id)
        ).tuples()
    )


def query_review_overview(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date,
    end: date,
) -> ReviewOverviewRead:
    return ReviewOverviewRead.model_validate(
        build_review_overview(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
        )
    )


def query_daily_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None,
    limit: int,
    offset: int,
) -> list[DailyReviewRead]:
    return [
        DailyReviewRead.model_validate(review)
        for review in list_daily_reviews(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            limit=limit,
            offset=offset,
        )
    ]


def save_daily_review_use_case(
    db: Session,
    *,
    user_id: str,
    payload: DailyReviewCreate,
) -> DailyReviewRead:
    review = create_or_update_daily_review(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        review_date=payload.review_date,
        market_summary=payload.market_summary,
        discipline_score=payload.discipline_score,
        mood_score=payload.mood_score,
        key_decisions=payload.key_decisions,
        action_items=payload.action_items,
    )
    db.commit()
    db.refresh(review)
    return DailyReviewRead.model_validate(review)


def query_trade_reviews(
    db: Session,
    *,
    user_id: str,
    trade_id: str | None,
    limit: int,
    offset: int,
) -> list[TradeReviewRead]:
    return [
        TradeReviewRead.model_validate(review)
        for review in list_trade_reviews(
            db,
            user_id=user_id,
            trade_id=trade_id,
            limit=limit,
            offset=offset,
        )
    ]


def save_trade_review_use_case(
    db: Session,
    *,
    user_id: str,
    payload: TradeReviewCreate,
) -> TradeReviewRead:
    review = create_or_update_trade_review(
        db,
        user_id=user_id,
        trade_id=payload.trade_id,
        review_date=payload.review_date,
        thesis=payload.thesis,
        execution_notes=payload.execution_notes,
        outcome=payload.outcome,
        lessons=payload.lessons,
    )
    db.commit()
    db.refresh(review)
    return TradeReviewRead.model_validate(review)


def create_mistake_review_use_case(
    db: Session,
    *,
    user_id: str,
    payload: MistakeReviewCreate,
) -> MistakeReviewRead:
    review = create_mistake_review(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        trade_review_id=payload.trade_review_id,
        mistake_type=payload.mistake_type,
        severity=payload.severity,
        description=payload.description,
        root_cause=payload.root_cause,
        prevention=payload.prevention,
        occurred_on=payload.occurred_on,
    )
    db.commit()
    db.refresh(review)
    return MistakeReviewRead.model_validate(review)


def query_mistake_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None,
    limit: int,
    offset: int,
) -> list[MistakeReviewRead]:
    return [
        MistakeReviewRead.model_validate(review)
        for review in list_mistake_reviews(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            limit=limit,
            offset=offset,
        )
    ]


def query_ledger_snapshots(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    limit: int,
    offset: int,
) -> list[LedgerSnapshotRead]:
    return [
        LedgerSnapshotRead.model_validate(snapshot)
        for snapshot in list_portfolio_ledger_snapshots(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            limit=limit,
            offset=offset,
        )
    ]


def capture_ledger_snapshot_use_case(
    db: Session,
    *,
    user_id: str,
    payload: LedgerSnapshotCapture,
) -> LedgerSnapshotRead:
    snapshot = capture_portfolio_ledger_snapshot(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        snapshot_date=payload.snapshot_date,
    )
    db.commit()
    db.refresh(snapshot)
    return LedgerSnapshotRead.model_validate(snapshot)


def query_performance_analytics(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date,
    end: date,
) -> PerformanceAnalyticsRead:
    return PerformanceAnalyticsRead.model_validate(
        build_performance_analytics(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
        )
    )


def query_performance_daily(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date | None,
    end: date | None,
    attribution_type: str | None,
    limit: int,
    offset: int,
) -> list[PerformanceDailyRead]:
    return [
        PerformanceDailyRead.model_validate(performance)
        for performance in list_performance_daily(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
            attribution_type=attribution_type,
            limit=limit,
            offset=offset,
        )
    ]


def rebuild_performance_daily_use_case(
    db: Session,
    *,
    user_id: str,
    payload: PerformanceDailyRebuild,
) -> PerformanceDailyRead:
    performance = rebuild_daily_performance(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        performance_date=payload.performance_date,
        dataset_snapshot_id=payload.dataset_snapshot_id,
    )
    db.commit()
    db.refresh(performance)
    return PerformanceDailyRead.model_validate(performance)


def query_monthly_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None,
    limit: int,
    offset: int,
) -> list[MonthlyReviewRead]:
    return [
        MonthlyReviewRead.model_validate(review)
        for review in list_monthly_reviews(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            limit=limit,
            offset=offset,
        )
    ]


def generate_monthly_review_use_case(
    db: Session,
    *,
    user_id: str,
    payload: MonthlyReviewGenerate,
) -> MonthlyReviewRead:
    review = aggregate_monthly_review(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        year=payload.year,
        month=payload.month,
    )
    db.commit()
    db.refresh(review)
    return MonthlyReviewRead.model_validate(review)
