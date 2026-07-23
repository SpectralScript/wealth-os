from sqlalchemy.orm import Session

from app.application.backtest_projections import backtest_run_to_read, load_reports_for_runs
from app.application.strategy_projections import (
    signal_to_read,
    strategy_run_to_read,
    strategy_to_read,
)
from app.core.time import now_china
from app.models import Signal
from app.schemas.market import InstrumentListResponse, InstrumentRead, MarketRead
from app.schemas.news import NewsArticleRead
from app.schemas.research_overview import ResearchOverviewRead
from app.schemas.watchlist import WatchlistRead
from app.services.backtests import list_backtests
from app.services.market import count_instruments, list_instruments, list_markets
from app.services.news import list_news_articles
from app.services.strategy_signals import list_signals, list_strategies, list_strategy_runs
from app.services.watchlist import list_watchlists

OVERVIEW_INSTRUMENT_LIMIT = 8
OVERVIEW_NEWS_LIMIT = 8
OVERVIEW_SIGNAL_LIMIT = 8
OVERVIEW_RUN_LIMIT = 5
OVERVIEW_BACKTEST_LIMIT = 5


def merge_signals_by_id(
    active_signals: list[Signal],
    highlighted_signals: list[Signal],
) -> list[Signal]:
    seen: set[str] = set()
    merged: list[Signal] = []
    for signal in [*highlighted_signals, *active_signals]:
        if signal.id not in seen:
            seen.add(signal.id)
            merged.append(signal)
    return merged


def build_research_overview(
    db: Session,
    *,
    user_id: str,
    highlighted_signal_id: str | None = None,
) -> ResearchOverviewRead:
    instruments = list_instruments(
        db,
        limit=OVERVIEW_INSTRUMENT_LIMIT,
        offset=0,
        sort="market",
    )
    instrument_total = count_instruments(db)
    strategies = list_strategies(db, owner_user_id=user_id)
    active_signals = list_signals(
        db,
        filters={
            "status": "active",
            "owner_user_id": user_id,
            "limit": OVERVIEW_SIGNAL_LIMIT,
        },
    )
    highlighted_signals = (
        list_signals(
            db,
            filters={
                "id": highlighted_signal_id,
                "owner_user_id": user_id,
                "limit": 1,
            },
        )
        if highlighted_signal_id
        else []
    )
    strategy_runs = list_strategy_runs(
        db,
        filters={"owner_user_id": user_id, "limit": OVERVIEW_RUN_LIMIT},
    )
    backtests = list_backtests(
        db,
        filters={"owner_user_id": user_id, "limit": OVERVIEW_BACKTEST_LIMIT},
    )
    reports = {report.backtest_run_id: report for report in load_reports_for_runs(db, backtests)}
    signals = merge_signals_by_id(active_signals, highlighted_signals)
    return ResearchOverviewRead(
        cache_key=(
            f"research-overview:v1:{user_id}:"
            f"{highlighted_signal_id or 'none'}"
        ),
        as_of=now_china(),
        markets=[MarketRead.model_validate(market) for market in list_markets(db)],
        instruments=InstrumentListResponse(
            items=[InstrumentRead.model_validate(item) for item in instruments],
            total=instrument_total,
            limit=OVERVIEW_INSTRUMENT_LIMIT,
            offset=0,
            has_next=len(instruments) < instrument_total,
        ),
        watchlists=[
            WatchlistRead.model_validate(watchlist) for watchlist in list_watchlists(db, user_id)
        ],
        news_articles=[
            NewsArticleRead.model_validate(article)
            for article in list_news_articles(db, limit=OVERVIEW_NEWS_LIMIT)
        ],
        strategies=[
            strategy_to_read(strategy, owner_user_id=user_id) for strategy in strategies
        ],
        signals=[signal_to_read(signal) for signal in signals],
        strategy_runs=[strategy_run_to_read(run) for run in strategy_runs],
        backtests=[backtest_run_to_read(run, reports.get(run.id)) for run in backtests],
    )
