"""复用股票名录、日线与缓存向自选股组提供盘后投影。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from redis.exceptions import RedisError

from app.core.canonical import stable_hash
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_chart import (
    project_market_trends,
    project_price_analytics,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _enabled_source,
    _market_series,
    _Source,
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
    from wealth_quant.providers.tushare.market_monitor import EquityListing

_SCHEMA = TypeAdapter(StockGroupMarketRead)
# 覆盖图表可配置的最长周期，切换指标时保持同一段指数历史。
STOCK_GROUP_INDICATOR_WARMUP = 250


def project_stock_group_indicators(
    market: StockGroupMarketRead, trend: MarketTrendParameters, period: int
) -> StockGroupMarketRead:
    if not market.rows:
        return market
    closes = [row.close for row in market.rows]
    trends = project_market_trends(closes, trend)
    visible = slice(-(period + 1), None)
    return market.model_copy(
        update={
            "rows": [
                row.model_copy(update={"trend": indicators})
                for row, indicators in zip(market.rows[visible], trends[visible], strict=True)
            ],
            "analytics": project_price_analytics(closes),
        }
    )


def _build_market(
    source: _Source,
    symbols: tuple[str, ...],
    cutoff: date,
    period: int,
    listings: dict[str, EquityListing],
) -> StockGroupMarketRead:
    from wealth_quant.providers.market_bars import MarketDayBar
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
    index = build_stock_group_index(
        window, bars, {symbol: item.listed_on for symbol, item in candidates.items()}
    )
    latest = {quote.symbol: quote for quote in index.quotes}
    for item in members:
        if quote := latest.get(item.symbol):
            item.close, item.return_ratio = quote.close, quote.return_ratio
    rows = [StockGroupPointRead.model_validate(row) for row in index.rows]
    valid = sum(quote.return_ratio is not None for quote in index.quotes)
    missing = any(result.status in {"delayed", "unavailable"} for result in series)
    incomplete = missing or len(rows) < len(window) or len(window) < period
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


def read_stock_group_market(symbols: tuple[str, ...], period: int) -> StockGroupMarketRead:
    from wealth_quant.providers.tushare import TushareProviderError

    if not symbols:
        return StockGroupMarketRead(status="empty")
    source = _enabled_source()
    if source is None:
        return StockGroupMarketRead(status="unconfigured")
    end = market_data_cutoff()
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
