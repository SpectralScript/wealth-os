from calendar import monthrange
from collections.abc import Iterable
from datetime import UTC, date, datetime, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DailyReview,
    MistakeReview,
    MonthlyReview,
    PerformanceDaily,
    Portfolio,
    Trade,
    TradeReview,
)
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


def list_trade_reviews(
    db: Session,
    *,
    user_id: str,
    trade_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[TradeReview]:
    query = select(TradeReview).where(TradeReview.user_id == user_id)
    if trade_id is not None:
        query = query.where(TradeReview.trade_id == trade_id)
    return list(
        db.scalars(
            query.order_by(TradeReview.review_date.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_performance_daily(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date | None = None,
    end: date | None = None,
    attribution_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[PerformanceDaily]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    query = select(PerformanceDaily).where(PerformanceDaily.portfolio_id == portfolio_id)
    if start is not None:
        query = query.where(PerformanceDaily.performance_date >= start)
    if end is not None:
        query = query.where(PerformanceDaily.performance_date <= end)
    if attribution_type is not None:
        query = query.where(PerformanceDaily.attribution_type == attribution_type)
    return list(
        db.scalars(
            query.order_by(PerformanceDaily.performance_date.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_mistake_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[MistakeReview]:
    query = select(MistakeReview).where(MistakeReview.user_id == user_id)
    if portfolio_id is not None:
        query = query.where(MistakeReview.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            query.order_by(MistakeReview.occurred_on.desc(), MistakeReview.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_monthly_reviews(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[MonthlyReview]:
    query = select(MonthlyReview).where(MonthlyReview.user_id == user_id)
    if portfolio_id is not None:
        query = query.where(MonthlyReview.portfolio_id == portfolio_id)
    return list(
        db.scalars(
            query.order_by(MonthlyReview.year.desc(), MonthlyReview.month.desc())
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
        message="交易复盘已创建。" if created else "交易复盘已更新。",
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
            raise ValueError("未找到交易复盘。")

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
        message="错误沉淀已创建。",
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


RETURN_RATE_QUANT = Decimal("0.00000001")
ZERO = Decimal("0")


def record_daily_performance(
    db: Session,
    *,
    portfolio_id: str,
    performance_date: date,
    attribution_type: str,
    beginning_equity: Decimal,
    ending_equity: Decimal,
    cash_flow: Decimal,
    realized_pnl: Decimal,
    unrealized_pnl: Decimal,
    fee: Decimal,
    attribution: dict[str, object],
) -> PerformanceDaily:
    portfolio = db.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    performance = db.scalar(
        select(PerformanceDaily).where(
            PerformanceDaily.portfolio_id == portfolio_id,
            PerformanceDaily.performance_date == performance_date,
            PerformanceDaily.attribution_type == attribution_type,
        )
    )
    if performance is None:
        performance = PerformanceDaily(
            portfolio_id=portfolio_id,
            performance_date=performance_date,
            attribution_type=attribution_type,
            beginning_equity=beginning_equity,
            ending_equity=ending_equity,
            cash_flow=cash_flow,
            realized_pnl=realized_pnl,
            unrealized_pnl=unrealized_pnl,
            fee=fee,
            return_rate=ZERO,
            attribution={},
        )
        db.add(performance)

    performance.beginning_equity = beginning_equity
    performance.ending_equity = ending_equity
    performance.cash_flow = cash_flow
    performance.realized_pnl = realized_pnl
    performance.unrealized_pnl = unrealized_pnl
    performance.fee = fee
    performance.return_rate = calculate_return_rate(
        beginning_equity=beginning_equity,
        ending_equity=ending_equity,
        cash_flow=cash_flow,
    )
    performance.attribution = attribution
    db.flush()
    db.refresh(performance)
    return performance


def calculate_return_rate(
    *,
    beginning_equity: Decimal,
    ending_equity: Decimal,
    cash_flow: Decimal,
) -> Decimal:
    if beginning_equity <= ZERO:
        return ZERO.quantize(RETURN_RATE_QUANT)
    return ((ending_equity - beginning_equity - cash_flow) / beginning_equity).quantize(
        RETURN_RATE_QUANT
    )


def aggregate_monthly_review(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    year: int,
    month: int,
) -> MonthlyReview:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    start_date = date(year, month, 1)
    end_date = date(year, month, monthrange(year, month)[1])
    db.flush()
    performance_items = list(
        db.scalars(
            select(PerformanceDaily)
            .where(
                PerformanceDaily.portfolio_id == portfolio_id,
                PerformanceDaily.attribution_type == "total",
                PerformanceDaily.performance_date >= start_date,
                PerformanceDaily.performance_date <= end_date,
            )
            .order_by(PerformanceDaily.performance_date.asc())
        )
    )
    mistake_items = list(
        db.scalars(
            select(MistakeReview).where(
                MistakeReview.user_id == user_id,
                MistakeReview.portfolio_id == portfolio_id,
                MistakeReview.occurred_on >= start_date,
                MistakeReview.occurred_on <= end_date,
            )
        )
    )

    total_return_rate = compound_return_rate(item.return_rate for item in performance_items)
    total_realized_pnl = sum_decimal(item.realized_pnl for item in performance_items)
    total_unrealized_pnl = sum_decimal(item.unrealized_pnl for item in performance_items)
    total_fee = sum_decimal(item.fee for item in performance_items)
    mistake_counts: dict[str, int] = {}
    for mistake in mistake_items:
        mistake_counts[mistake.mistake_type] = mistake_counts.get(mistake.mistake_type, 0) + 1

    review = db.scalar(
        select(MonthlyReview).where(
            MonthlyReview.user_id == user_id,
            MonthlyReview.portfolio_id == portfolio_id,
            MonthlyReview.year == year,
            MonthlyReview.month == month,
        )
    )
    created = review is None
    if review is None:
        review = MonthlyReview(
            user_id=user_id,
            portfolio=portfolio,
            year=year,
            month=month,
            summary="",
            performance_summary={},
            attribution_summary={},
            mistake_summary={},
            action_items=[],
        )
        db.add(review)

    review.performance_summary = {
        "trading_days": len(performance_items),
        "total_return_rate": format_decimal(total_return_rate),
        "total_realized_pnl": format_decimal(total_realized_pnl),
        "total_unrealized_pnl": format_decimal(total_unrealized_pnl),
        "total_fee": format_decimal(total_fee),
    }
    review.attribution_summary = {
        "total_pnl": format_decimal(total_realized_pnl + total_unrealized_pnl),
        "fee": format_decimal(total_fee),
    }
    review.mistake_summary = dict(mistake_counts)
    db.flush()
    write_audit(
        db,
        action="reviews.monthly_create" if created else "reviews.monthly_update",
        entity_type="monthly_review",
        entity_id=review.id,
        user_id=user_id,
        message="周期总结已生成。" if created else "周期总结已更新。",
        details={
            "portfolio_id": portfolio_id,
            "year": year,
            "month": month,
        },
    )
    db.flush()
    db.refresh(review)
    return review


def build_review_overview(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    start: date,
    end: date,
) -> dict[str, object]:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")

    daily_reviews = list(
        db.scalars(
            select(DailyReview).where(
                DailyReview.user_id == user_id,
                DailyReview.portfolio_id == portfolio_id,
                DailyReview.review_date >= start,
                DailyReview.review_date <= end,
            )
        )
    )
    trade_reviews = list(
        db.scalars(
            select(TradeReview).where(
                TradeReview.user_id == user_id,
                TradeReview.portfolio_id == portfolio_id,
                TradeReview.review_date >= start,
                TradeReview.review_date <= end,
            )
        )
    )
    trade_start = datetime.combine(start, time.min, tzinfo=UTC)
    trade_end = datetime.combine(end, time.max, tzinfo=UTC)
    trades = list(
        db.scalars(
            select(Trade).where(
                Trade.user_id == user_id,
                Trade.portfolio_id == portfolio_id,
                Trade.traded_at >= trade_start,
                Trade.traded_at <= trade_end,
            )
        )
    )
    mistakes = list(
        db.scalars(
            select(MistakeReview).where(
                MistakeReview.user_id == user_id,
                MistakeReview.portfolio_id == portfolio_id,
                MistakeReview.occurred_on >= start,
                MistakeReview.occurred_on <= end,
            )
        )
    )
    performance_items = list(
        db.scalars(
            select(PerformanceDaily)
            .where(
                PerformanceDaily.portfolio_id == portfolio_id,
                PerformanceDaily.attribution_type == "total",
                PerformanceDaily.performance_date >= start,
                PerformanceDaily.performance_date <= end,
            )
            .order_by(PerformanceDaily.performance_date.asc())
        )
    )
    latest_performance = performance_items[-1] if performance_items else None
    total_realized_pnl = sum_decimal(item.realized_pnl for item in performance_items)
    total_unrealized_pnl = sum_decimal(item.unrealized_pnl for item in performance_items)
    total_fee = sum_decimal(item.fee for item in performance_items)

    return {
        "portfolio_id": portfolio_id,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "daily_review_count": len(daily_reviews),
        "trade_count": len(trades),
        "trade_review_count": len(trade_reviews),
        "mistake_count": len(mistakes),
        "open_action_item_count": sum(len(review.action_items) for review in daily_reviews),
        "latest_performance_date": (
            latest_performance.performance_date.isoformat() if latest_performance else None
        ),
        "latest_return_rate": (
            format_decimal(latest_performance.return_rate)
            if latest_performance
            else format_decimal(ZERO.quantize(RETURN_RATE_QUANT))
        ),
        "total_return_rate": format_decimal(
            compound_return_rate(item.return_rate for item in performance_items)
        ),
        "total_realized_pnl": format_decimal(total_realized_pnl),
        "total_unrealized_pnl": format_decimal(total_unrealized_pnl),
        "total_fee": format_decimal(total_fee),
        "net_pnl": format_decimal(total_realized_pnl + total_unrealized_pnl),
    }


def sum_decimal(values: Iterable[Decimal]) -> Decimal:
    return sum(values, ZERO)


def compound_return_rate(values: Iterable[Decimal]) -> Decimal:
    compound = Decimal("1")
    has_value = False
    for value in values:
        has_value = True
        compound *= Decimal("1") + value
    if not has_value:
        return ZERO.quantize(RETURN_RATE_QUANT)
    return (compound - Decimal("1")).quantize(RETURN_RATE_QUANT)


def format_decimal(value: Decimal) -> str:
    return str(value)
