from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DailyReview, MistakeReview, Trade, TradeReview
from app.services.auth import write_audit
from app.services.portfolio import get_portfolio


def list_daily_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DailyReview]:
    query = select(DailyReview).where(DailyReview.user_id == user_id)
    if portfolio_id is not None:
        query = query.where(DailyReview.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            query.order_by(DailyReview.review_date.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def create_or_update_daily_review(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    review_date: date,
    market_summary: str | None = None,
    discipline_score: int | None = None,
    mood_score: int | None = None,
    key_decisions: list[str] | None = None,
    action_items: list[str] | None = None,
) -> DailyReview:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    review = db.scalar(
        select(DailyReview).where(
            DailyReview.user_id == user_id,
            DailyReview.portfolio_id == portfolio_id,
            DailyReview.review_date == review_date,
        )
    )
    created = review is None
    if review is None:
        review = DailyReview(
            user_id=user_id,
            portfolio=portfolio,
            review_date=review_date,
            market_summary="",
            discipline_score=None,
            mood_score=None,
            key_decisions=[],
            action_items=[],
        )
        db.add(review)

    review.market_summary = market_summary if market_summary is not None else review.market_summary
    review.discipline_score = discipline_score
    review.mood_score = mood_score
    review.key_decisions = key_decisions if key_decisions is not None else review.key_decisions
    review.action_items = action_items if action_items is not None else review.action_items
    db.flush()
    write_audit(
        db,
        action="reviews.daily_create" if created else "reviews.daily_update",
        entity_type="daily_review",
        entity_id=review.id,
        user_id=user_id,
        message="每日复盘已创建。" if created else "每日复盘已更新。",
        details={
            "portfolio_id": portfolio_id,
            "review_date": review_date.isoformat(),
        },
    )
    db.flush()
    db.refresh(review)
    return review


def create_or_update_trade_review(
    db: Session,
    *,
    user_id: str,
    trade_id: str,
    review_date: date,
    thesis: str | None = None,
    execution_notes: str | None = None,
    outcome: str,
    lessons: list[str] | None = None,
) -> TradeReview:
    trade = db.scalar(select(Trade).where(Trade.id == trade_id, Trade.user_id == user_id))
    if trade is None:
        raise ValueError("未找到成交。")

    review = db.scalar(select(TradeReview).where(TradeReview.trade_id == trade_id))
    created = review is None
    if review is None:
        review = TradeReview(
            user_id=user_id,
            portfolio_id=trade.portfolio_id,
            trade=trade,
            review_date=review_date,
            thesis="",
            execution_notes="",
            outcome=outcome,
            lessons=[],
        )
        db.add(review)

    review.review_date = review_date
    review.thesis = thesis if thesis is not None else review.thesis
    review.execution_notes = (
        execution_notes if execution_notes is not None else review.execution_notes
    )
    review.outcome = outcome
    review.lessons = lessons if lessons is not None else review.lessons
    db.flush()
    write_audit(
        db,
        action="reviews.trade_create" if created else "reviews.trade_update",
        entity_type="trade_review",
        entity_id=review.id,
        user_id=user_id,
        message="单笔复盘已创建。" if created else "单笔复盘已更新。",
        details={
            "portfolio_id": trade.portfolio_id,
            "trade_id": trade_id,
            "review_date": review_date.isoformat(),
        },
    )
    db.flush()
    db.refresh(review)
    return review


def create_mistake_review(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    trade_review_id: str | None,
    mistake_type: str,
    severity: str,
    description: str,
    root_cause: str | None,
    prevention: str | None,
    occurred_on: date,
) -> MistakeReview:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    trade_review = None
    if trade_review_id is not None:
        trade_review = db.scalar(
            select(TradeReview).where(
                TradeReview.id == trade_review_id,
                TradeReview.user_id == user_id,
                TradeReview.portfolio_id == portfolio_id,
            )
        )
        if trade_review is None:
            raise ValueError("未找到单笔复盘。")

    mistake = MistakeReview(
        user_id=user_id,
        portfolio=portfolio,
        trade_review=trade_review,
        mistake_type=mistake_type,
        severity=severity,
        description=description,
        root_cause=root_cause,
        prevention=prevention,
        occurred_on=occurred_on,
    )
    db.add(mistake)
    db.flush()
    write_audit(
        db,
        action="reviews.mistake_create",
        entity_type="mistake_review",
        entity_id=mistake.id,
        user_id=user_id,
        message="错误复盘已创建。",
        details={
            "portfolio_id": portfolio_id,
            "trade_review_id": trade_review_id,
            "mistake_type": mistake_type,
            "occurred_on": occurred_on.isoformat(),
        },
    )
    db.flush()
    db.refresh(mistake)
    return mistake
