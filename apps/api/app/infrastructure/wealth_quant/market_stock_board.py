"""为个股看板提供经权限与交易日期约束的盘后数据。"""

from dataclasses import replace
from datetime import date, timedelta

from pydantic import TypeAdapter
from redis.exceptions import RedisError

from app.core.time import now_china
from app.domain.financial_objects import is_sh_sz_a_stock
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _enabled_source,
    _Source,
    read_equity_session,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.market_sentiment import read_or_load_sentiment_session
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.market_stock_board import (
    MarketStockBoardRead,
    StockBoardSection,
    StockQuoteBoardsRead,
    StockRankRowRead,
)

_SCHEMA = TypeAdapter(MarketStockBoardRead)
_RECENT_SESSIONS = 10


def _annotate_rows(rows: list[StockRankRowRead], boards: dict[str, str | None]) -> None:
    for row in rows:
        row.listing_board = stock_listing_board(row.symbol, boards.get(row.symbol))


def _quote_boards(source: _Source, day: date) -> StockQuoteBoardsRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import equity_listing_names
    from wealth_quant.providers.tushare.stock_rankings import (
        ANOMALY_RANKS,
        ANOMALY_THRESHOLD,
        TURNOVER_RANKS,
        stock_limit_rankings,
        stock_quote_rankings,
    )

    listings = read_market_listings(source)
    names = equity_listing_names(listings)
    boards = {row.symbol: row.board for row in listings}
    market = read_equity_session(
        f"{_SERIES_CACHE}:equal:{source.key}",
        day,
        source.provider(),
        listings,
        require_closes=True,
        require_amounts=True,
    )
    stock_market = replace(
        market,
        returns={code: value for code, value in market.returns.items() if is_sh_sz_a_stock(code)},
        amounts_cny={
            code: value for code, value in market.amounts_cny.items() if is_sh_sz_a_stock(code)
        }
        if market.amounts_cny is not None
        else None,
    )
    moves, turnover = stock_quote_rankings(stock_market, names)
    result = StockQuoteBoardsRead(
        limit_up=None,
        limit_down=None,
        moves=[StockRankRowRead.model_validate(row) for row in moves],
        turnover=[StockRankRowRead.model_validate(row) for row in turnover]
        if turnover is not None
        else None,
        move_threshold=ANOMALY_THRESHOLD,
        move_size=ANOMALY_RANKS,
        turnover_size=TURNOVER_RANKS,
    )
    _annotate_rows(result.moves, boards)
    _annotate_rows(result.turnover or [], boards)
    try:
        sentiment = read_or_load_sentiment_session(source, market)
        stock_quotes = replace(
            sentiment,
            quotes={
                code: quote for code, quote in sentiment.quotes.items() if is_sh_sz_a_stock(code)
            },
        )
        up, down = stock_limit_rankings(stock_market, stock_quotes, names)
    except (TushareProviderError, RedisError, KeyError, TypeError, ValueError):
        return result
    result.limit_up = [StockRankRowRead.model_validate(row) for row in up]
    result.limit_down = [StockRankRowRead.model_validate(row) for row in down]
    _annotate_rows(result.limit_up, boards)
    _annotate_rows(result.limit_down, boards)
    result.unverified_limits = sum(is_sh_sz_a_stock(code) for code in sentiment.unknown)
    return result


def read_market_stock_board(
    section: StockBoardSection, requested: date | None
) -> MarketStockBoardRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.stock_rankings import market_stock_disclosures

    source = _enabled_source()
    if source is None:
        return MarketStockBoardRead(status="unconfigured", trading_days=[])
    end = market_data_cutoff()
    try:
        days = list(
            reversed(
                read_market_calendar(source, end - timedelta(days=45), end)[-_RECENT_SESSIONS:]
            )
        )
    except (TushareProviderError, RedisError, KeyError, TypeError, ValueError):
        days = []
    if not days:
        return MarketStockBoardRead(status="unavailable", trading_days=[])
    day = requested or days[0]
    if day not in days:
        return MarketStockBoardRead(status="out_of_range", trading_days=days, trade_date=day)

    now = now_china()
    pending = MarketStockBoardRead(status="pending", trading_days=days, trade_date=day)
    if section == "disclosures" and day == now.date() and now.hour < 20:
        return pending

    key = f"{_SERIES_CACHE}:stock-board:v4:{source.key}:{section}:{day}"
    cached = _read_cache(key, _SCHEMA)
    if cached is not None:
        return cached.model_copy(update={"trading_days": days})
    with refresh_lock(key) as acquired:
        cached = _read_cache(key, _SCHEMA)
        if cached is not None:
            return cached.model_copy(update={"trading_days": days})
        if not acquired:
            return pending
        result = MarketStockBoardRead(status="ok", trading_days=days, trade_date=day)
        ttl = 86_400 if day < now.date() else 900
        try:
            if section == "quotes":
                result.quotes = _quote_boards(source, day)
                if result.quotes.limit_up is None or result.quotes.turnover is None:
                    ttl = 60
            else:
                boards = {listing.symbol: listing.board for listing in read_market_listings(source)}
                disclosures = market_stock_disclosures(
                    source.provider(),
                    day,
                    {code for code in boards if is_sh_sz_a_stock(code)},
                )
                result.disclosures = [StockRankRowRead.model_validate(row) for row in disclosures]
                _annotate_rows(result.disclosures, boards)
                if not disclosures and day == now.date() and now.hour < 21:
                    result, ttl = pending, 60
        except (TushareProviderError, RedisError, KeyError, TypeError, ValueError):
            result.status, ttl = "unavailable", 45
        _write_cache(key, _SCHEMA.dump_json(result), ttl)
        return result
