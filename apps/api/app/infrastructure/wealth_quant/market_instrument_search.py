"""聚合已授权的标的名录并复用缓存。"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache, partial
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from redis.exceptions import RedisError

from app.core.time import now_china
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    BENCHMARKS,
    _enabled_source,
    _Source,
    read_market_listings,
)
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.market_instrument_search import (
    InstrumentSearchScope,
    MarketInstrumentMatchRead,
    MarketInstrumentSearchRead,
)
from app.schemas.market_stock_group import StockSearchItemRead, StockSearchRead

if TYPE_CHECKING:
    from wealth_quant.providers.instrument_search import SearchInstrument

_RETRY = TypeAdapter(bool)
_INDEX_ALIASES = {
    "000001.SH": ("上证综指", "沪指", "SZZS"),
    "399001.SZ": ("深证指数", "深成指", "SZCZ"),
    "000300.SH": ("HS300",),
    "399006.SZ": ("创业板指数", "CYBZ"),
    "881001.WI": ("Wind全A",),
}


@lru_cache(maxsize=1)
def _catalog_schema() -> TypeAdapter[tuple[SearchInstrument, ...]]:
    from wealth_quant.providers.instrument_search import SearchInstrument

    return TypeAdapter(tuple[SearchInstrument, ...])


def _directory(
    source: _Source, directory: str, today: date, load: Callable[[], tuple[SearchInstrument, ...]]
) -> tuple[SearchInstrument, ...] | None:
    from wealth_quant.providers.tushare import TushareProviderError

    key = f"{_SERIES_CACHE}:instrument-directory:v1:{source.key}:{directory}:{today}"
    schema = _catalog_schema()
    cached = _read_cache(key, schema)
    if cached is not None:
        return cached
    if _read_cache(f"{key}:retry", _RETRY):
        return None
    with refresh_lock(key, wait=6) as acquired:
        cached = _read_cache(key, schema)
        if cached is not None:
            return cached
        if not acquired or _read_cache(f"{key}:retry", _RETRY):
            return None
        try:
            catalog = load()
        except (TushareProviderError, RedisError, ValueError, TypeError, KeyError):
            _write_cache(f"{key}:retry", "true", 90)
            return None
        _write_cache(key, schema.dump_json(catalog), 86_400)
        return catalog


def search_market_instruments(
    keyword: str, scope: InstrumentSearchScope
) -> MarketInstrumentSearchRead:
    from wealth_quant.providers.instrument_search import SearchInstrument, search_instruments
    from wealth_quant.providers.tushare.instrument_search import (
        INDEX_SEARCH_MARKETS,
        listed_stock_instruments,
        market_fund_instruments,
        market_index_instruments,
    )

    if not keyword.strip():
        return MarketInstrumentSearchRead(status="ok", items=[])

    source = _enabled_source()
    today = now_china().date()
    preferred = {
        item.symbol: SearchInstrument(
            "index", item.symbol, item.name, aliases=_INDEX_ALIASES.get(item.symbol, ())
        )
        for item in BENCHMARKS
        if scope in {"all", "index"}
    }
    directories: list[tuple[str, Callable[[], tuple[SearchInstrument, ...]]]] = []
    if source is not None:
        configured = source
        if scope in {"all", "stock"}:
            directories.append(
                ("stock", lambda: listed_stock_instruments(read_market_listings(configured), today))
            )
        if scope in {"all", "fund"}:
            directories.append(
                ("fund", lambda: market_fund_instruments(configured.provider(), today))
            )
        if scope in {"all", "index"}:

            def load_index(market: str) -> tuple[SearchInstrument, ...]:
                return market_index_instruments(configured.provider(), market, today)

            directories.extend(
                (f"index:{market}", partial(load_index, market)) for market in INDEX_SEARCH_MARKETS
            )

        def load(
            entry: tuple[str, Callable[[], tuple[SearchInstrument, ...]]],
        ) -> tuple[SearchInstrument, ...] | None:
            return _directory(configured, entry[0], today, entry[1])

        if len(directories) == 1:
            sections = [load(directories[0])]
        else:
            with ThreadPoolExecutor(max_workers=6) as pool:
                sections = list(pool.map(load, directories))
    else:
        sections = []

    # 保留页面的常用名称，同时保留来源的全称与分类用于查找。
    catalog = []
    for section in sections:
        for item in section or ():
            pinned = preferred.get(item.symbol) if item.kind == "index" else None
            if pinned:
                preferred[item.symbol] = SearchInstrument(
                    item.kind,
                    item.symbol,
                    pinned.name,
                    item.full_name,
                    item.initials,
                    item.category,
                    tuple(dict.fromkeys((*pinned.aliases, item.name, *item.aliases))),
                )
            else:
                catalog.append(item)
    ranked = search_instruments((*preferred.values(), *catalog), keyword)
    items = [
        MarketInstrumentMatchRead(
            kind=item.kind,
            symbol=item.symbol,
            name=item.name,
            category=item.category,
            listing_board=stock_listing_board(item.symbol, item.category)
            if item.kind == "stock"
            else None,
        )
        for item in ranked
    ]
    if source is None:
        return MarketInstrumentSearchRead(status="unconfigured", items=items)
    if all(section is not None for section in sections):
        return MarketInstrumentSearchRead(status="ok", items=items)
    return MarketInstrumentSearchRead(
        status="partial"
        if items or any(section is not None for section in sections)
        else "unavailable",
        items=items,
    )


def search_market_stocks(keyword: str) -> StockSearchRead:
    """保持旧股票搜索接口的响应契约。"""
    result = search_market_instruments(keyword, "stock")
    status = "ok" if result.status == "partial" else result.status
    return StockSearchRead(
        status=status,
        items=[StockSearchItemRead(symbol=item.symbol, name=item.name) for item in result.items],
    )
