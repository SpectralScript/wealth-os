from datetime import date
from typing import Literal

from sqlalchemy.orm import Session

from app.core.time import now_china
from app.schemas.order import TradeRead
from app.schemas.portfolio import PortfolioRead
from app.schemas.review import (
    DailyReviewRead,
    LedgerSnapshotRead,
    MistakeReviewRead,
    MonthlyReviewRead,
    PerformanceAnalyticsRead,
    PerformanceDailyRead,
    ReviewOverviewRead,
    ReviewWorkspaceOverviewRead,
    TradeReviewRead,
)
from app.services.ledger_snapshots import list_portfolio_ledger_snapshots
from app.services.orders import list_trades
from app.services.portfolio import list_portfolios
from app.services.reviews import (
    build_performance_analytics,
    build_review_overview,
    list_daily_reviews,
    list_mistake_reviews,
    list_monthly_reviews,
    list_performance_daily,
    list_trade_reviews,
)

ReviewWorkspace = Literal["overview", "journal", "trades", "performance"]


class ReviewWorkspacePortfolioNotFoundError(LookupError):
    """复盘工作区指定的组合不存在或不属于当前用户。"""


def query_review_workspace_overview(
    db: Session,
    *,
    user_id: str,
    workspace: ReviewWorkspace,
    portfolio_id: str | None,
    initial_trade_id: str | None,
    start: date,
    end: date,
    analytics_start: date,
    analytics_end: date,
) -> ReviewWorkspaceOverviewRead:
    portfolio_models = list_portfolios(db, user_id)
    portfolios = [PortfolioRead.model_validate(portfolio) for portfolio in portfolio_models]
    initial_trades = (
        list_trades(db, user_id=user_id, trade_id=initial_trade_id, limit=1, offset=0)
        if initial_trade_id
        else []
    )
    selected_portfolio_id = (
        portfolio_id
        or (initial_trades[0].portfolio_id if initial_trades else None)
        or (portfolios[0].id if portfolios else None)
    )
    if selected_portfolio_id and all(
        portfolio.id != selected_portfolio_id for portfolio in portfolios
    ):
        raise ReviewWorkspacePortfolioNotFoundError(selected_portfolio_id)

    overview: ReviewOverviewRead | None = None
    daily_reviews: list[DailyReviewRead] = []
    trades: list[TradeRead] = [TradeRead.model_validate(trade) for trade in initial_trades]
    trade_reviews: list[TradeReviewRead] = []
    mistake_reviews: list[MistakeReviewRead] = []
    performance_items: list[PerformanceDailyRead] = []
    monthly_reviews: list[MonthlyReviewRead] = []
    performance_analytics: PerformanceAnalyticsRead | None = None
    ledger_snapshots: list[LedgerSnapshotRead] = []
    findings: list[str] = []

    if selected_portfolio_id and portfolio_id:
        if workspace == "overview":
            overview = ReviewOverviewRead.model_validate(
                build_review_overview(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    start=start,
                    end=end,
                )
            )
            if overview.open_action_item_count:
                findings.append(
                    f"当前有 {overview.open_action_item_count} 个复盘事项尚未闭环。"
                )
        elif workspace == "journal":
            daily_reviews = [
                DailyReviewRead.model_validate(review)
                for review in list_daily_reviews(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    limit=20,
                    offset=0,
                )
            ]
        elif workspace == "trades":
            trade_models = [
                trade
                for trade in list_trades(
                    db,
                    user_id=user_id,
                    trade_id=None,
                    limit=100,
                    offset=0,
                )
                if trade.portfolio_id == selected_portfolio_id
            ][:20]
            trades = [TradeRead.model_validate(trade) for trade in trade_models]
            trade_reviews = [
                TradeReviewRead.model_validate(review)
                for review in list_trade_reviews(
                    db,
                    user_id=user_id,
                    limit=100,
                    offset=0,
                )
                if review.portfolio_id == selected_portfolio_id
            ][:20]
            mistake_reviews = [
                MistakeReviewRead.model_validate(review)
                for review in list_mistake_reviews(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    limit=20,
                    offset=0,
                )
            ]
        else:
            performance_items = [
                PerformanceDailyRead.model_validate(item)
                for item in list_performance_daily(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    attribution_type="total",
                    limit=20,
                    offset=0,
                )
            ]
            monthly_reviews = [
                MonthlyReviewRead.model_validate(review)
                for review in list_monthly_reviews(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    limit=12,
                    offset=0,
                )
            ]
            mistake_reviews = [
                MistakeReviewRead.model_validate(review)
                for review in list_mistake_reviews(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    limit=20,
                    offset=0,
                )
            ]
            performance_analytics = PerformanceAnalyticsRead.model_validate(
                build_performance_analytics(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    start=analytics_start,
                    end=analytics_end,
                )
            )
            findings.extend(performance_analytics.findings)
            ledger_snapshots = [
                LedgerSnapshotRead.model_validate(snapshot)
                for snapshot in list_portfolio_ledger_snapshots(
                    db,
                    user_id=user_id,
                    portfolio_id=selected_portfolio_id,
                    limit=100,
                    offset=0,
                )
            ]

    cache_scope = selected_portfolio_id or "none"
    return ReviewWorkspaceOverviewRead(
        cache_key=(
            f"review-workspace:v1:{user_id}:{workspace}:{cache_scope}:"
            f"{start.isoformat()}:{end.isoformat()}:"
            f"{analytics_start.isoformat()}:{analytics_end.isoformat()}"
        ),
        as_of=now_china(),
        workspace=workspace,
        findings=findings,
        selected_portfolio_id=selected_portfolio_id,
        portfolios=portfolios,
        overview=overview,
        daily_reviews=daily_reviews,
        trades=trades,
        trade_reviews=trade_reviews,
        mistake_reviews=mistake_reviews,
        performance_items=performance_items,
        monthly_reviews=monthly_reviews,
        performance_analytics=performance_analytics,
        ledger_snapshots=ledger_snapshots,
    )
