"""复用股票名录、日线与缓存向自选股组提供盘后投影。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.features.chart_bars import ChartBar, aggregate_chart_bars

from app.core.canonical import stable_hash
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_chart import (
    CHART_HISTORY_FIRST,
    ChartBarPeriod,
    project_market_trends,
    project_price_analytics,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _enabled_source,
    _market_series,
    _Source,
    observation_bars,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.market_monitor import MarketMonitorSeries
from app.schemas.market_stock_group import (
    StockGroupMarketRead,
    StockGroupMemberRead,
    StockGroupPointRead,
    StockGroupStatus,
)
from app.schemas.market_trend import MarketTrendParameters

if TYPE_CHECKING:
    from wealth_quant.providers.market_bars import MarketDayBar
    from wealth_quant.providers.tushare.market_monitor import EquityListing

_SCHEMA = TypeAdapter(StockGroupMarketRead)
# 覆盖图表可配置的最长周期，切换指标时保持同一段指数历史。
STOCK_GROUP_INDICATOR_WARMUP = 250


def project_stock_group_indicators(
    market: StockGroupMarketRead,
    trend: MarketTrendParameters | None,
    period: int,
    *,
    before: date | None = None,
) -> StockGroupMarketRead:
    if not market.rows:
        return market
    closes = [row.close for row in market.rows]
    trends = project_market_trends(closes, trend) if trend is not None else [None] * len(closes)
    eligible = sum(before is None or row.trade_date < before for row in market.rows)
    start = max(0, eligible - period - 1)
    visible = slice(start, eligible)
    rows = [
        row.model_copy(update={"trend": indicators})
        for row, indicators in zip(market.rows[visible], trends[visible], strict=True)
    ]
    return market.model_copy(
        update={
            "rows": rows,
            "next_before": rows[0].trade_date if start and rows else None,
            "price_history": [
                point
                for point in market.price_history
                if rows and rows[0].trade_date <= point.date <= rows[-1].trade_date
            ],
            "analytics": project_price_analytics(closes) if trend is not None else market.analytics,
        }
    )


def aggregate_stock_group_market(
    market: StockGroupMarketRead, bar_period: ChartBarPeriod
) -> StockGroupMarketRead:
    source = {row.trade_date: row for row in market.rows}
    points = aggregate_chart_bars(_chart_bars(market), bar_period)
    return market.model_copy(
        update={
            "rows": [
                source[row.trade_date].model_copy(
                    update={
                        "return_ratio": (
                            row.close / row.previous_close - 1
                            if row.close is not None and row.previous_close is not None
                            else None
                        )
                    }
                )
                for row in points
            ]
        }
    )


def _chart_bars(market: StockGroupMarketRead) -> list[ChartBar]:
    return [
        ChartBar(
            row.trade_date,
            None,
            None,
            None,
            row.close,
            row.close / (1 + row.return_ratio) if row.return_ratio is not None else None,
        )
        for row in market.rows
    ]


def project_stock_group_price_history(market: StockGroupMarketRead) -> StockGroupMarketRead:
    from app.infrastructure.wealth_quant.strategy_history import project_daily_price_history

    source = _enabled_source()
    if source is None or not market.rows:
        return market
    bars = _chart_bars(market)
    benchmark = _market_series(
        "000300.SH", "index", bars[0].trade_date, bars[-1].trade_date, source
    )
    start = bars[0].trade_date
    points = project_daily_price_history(
        bars, observation_bars(benchmark.rows), start, extended=True
    )
    return market.model_copy(update={"price_history": points})


def _build_market(
    source: _Source,
    symbols: tuple[str, ...],
    cutoff: date,
    period: int,
    listings: dict[str, EquityListing],
) -> StockGroupMarketRead:
    from wealth_quant.providers.tushare.stock_group import STOCK_GROUP_BASE, build_stock_group_index

    lookback = max(365, 2 * (period + 1) + 30)
    days = read_market_calendar(source, cutoff - timedelta(days=lookback), cutoff)[-(period + 1) :]
    candidates = {symbol: listings[symbol] for symbol in symbols if symbol in listings}
    members = [
        StockGroupMemberRead(
            symbol=symbol,
            name=listings[symbol].name if symbol in listings else None,
            eligible=symbol in candidates,
            listing_board=stock_listing_board(
                symbol, listings[symbol].board if symbol in listings else None
            ),
        )
        for symbol in symbols
    ]
    if not days:
        return StockGroupMarketRead(status="unavailable", members=members)
    if not candidates:
        return StockGroupMarketRead(status="empty", members=members, trade_date=days[-1])
    window = days[1:]
    if not window:
        return StockGroupMarketRead(status="empty", members=members, trade_date=days[-1])

    bars, missing = read_stock_group_bars(source, window, candidates)
    index = build_stock_group_index(
        window, bars, {symbol: item.listed_on for symbol, item in candidates.items()}
    )
    latest = {quote.symbol: quote for quote in index.quotes}
    for item in members:
        if quote := latest.get(item.symbol):
            item.close, item.return_ratio = quote.close, quote.return_ratio
    rows = [StockGroupPointRead.model_validate(row) for row in index.rows]
    valid = sum(quote.return_ratio is not None for quote in index.quotes)
    incomplete = bool(missing) or len(rows) < len(window) or len(window) < period
    if rows:
        # 基点对应首个有效收益之前的交易日，避免把首日收益当作 0。
        baseline = days[days.index(rows[0].trade_date) - 1]
        rows.insert(
            0,
            StockGroupPointRead(
                trade_date=baseline, close=STOCK_GROUP_BASE, return_ratio=None, constituents=None
            ),
        )
    status: StockGroupStatus = "incomplete" if incomplete else "ok"
    if not rows:
        status = "unavailable" if missing else "empty"
    return StockGroupMarketRead(
        status=status,
        trade_date=days[-1],
        members=members,
        rows=rows,
        base_level=STOCK_GROUP_BASE if rows else None,
        valid_members=valid,
    )


def read_stock_group_bars(
    source: _Source, window: tuple[date, ...], candidates: dict[str, EquityListing]
) -> tuple[dict[str, list[MarketDayBar]], set[str]]:
    from wealth_quant.providers.market_bars import MarketDayBar

    def load(symbol: str) -> MarketMonitorSeries:
        listing = candidates[symbol]
        end = (
            min(window[-1], listing.delisted_on - timedelta(days=1))
            if listing.delisted_on
            else window[-1]
        )
        start = max(window[0], listing.listed_on)
        if start > end:
            return MarketMonitorSeries(
                symbol=symbol, kind="stock", status="empty", source="TuShare", rows=[]
            )
        return _market_series(symbol, "stock", start, end, source)

    with ThreadPoolExecutor(max_workers=5) as pool:
        series = list(pool.map(load, candidates))
    bars = {
        result.symbol: [
            MarketDayBar(
                row.trade_date,
                row.open,
                row.high,
                row.low,
                row.close,
                row.previous_close,
                row.volume,
                row.amount,
            )
            for row in result.rows
        ]
        for result in series
    }
    return bars, {result.symbol for result in series if result.status in {"delayed", "unavailable"}}


def read_stock_group_market(
    symbols: tuple[str, ...], period: int, *, as_of: date | None = None
) -> StockGroupMarketRead:
    from wealth_quant.providers.tushare import TushareProviderError

    if not symbols:
        return StockGroupMarketRead(status="empty")
    source = _enabled_source()
    if source is None:
        return StockGroupMarketRead(status="unconfigured")
    cutoff = market_data_cutoff()
    end = min(cutoff, as_of) if as_of is not None else cutoff
    if end < CHART_HISTORY_FIRST:
        return StockGroupMarketRead(status="empty")
    symbols = tuple(sorted(set(symbols)))
    key = f"wealth-os:stock-group:v2:{stable_hash((source.key, end, period, symbols))}"
    cached = _read_cache(key, _SCHEMA)
    if cached is not None:
        return cached
    with refresh_lock(key, timeout=90, wait=8) as acquired:
        cached = _read_cache(key, _SCHEMA)
        if cached is not None:
            return cached
        if not acquired:
            return StockGroupMarketRead(status="unavailable")
        try:
            listings = {row.symbol: row for row in read_market_listings(source)}
            result = _build_market(source, symbols, end, period, listings)
        except (TushareProviderError, RedisError, ValueError, KeyError, TypeError):
            result = StockGroupMarketRead(status="unavailable")
        _write_cache(key, _SCHEMA.dump_json(result), 900 if result.status == "ok" else 60)
        return result
