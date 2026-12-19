"""聚合已授权的标的名录并复用缓存。"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial

from pydantic import TypeAdapter
from wealth_quant.providers.instrument_search import SearchInstrument, search_instruments
from wealth_quant.providers.tushare import TushareProviderError
from wealth_quant.providers.tushare.instrument_search import (
    INDEX_SEARCH_MARKETS,
    DatedSearchInstrument,
    active_market_instruments,
    listed_stock_instruments,
    market_fund_directory,
    market_index_directory,
)

from app.core.time import now_china
from app.domain.financial_objects import is_beijing_exchange_index, is_beijing_stock
from app.infrastructure.managed_tushare import ManagedTushareSource as _Source
from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_board_scope import beijing_only_boards
from app.infrastructure.wealth_quant.market_directory_cache import (
    DailyDirectory,
    market_directory_day,
    read_daily_directory,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    BENCHMARKS,
    read_market_listing_directory,
)
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.market_instrument_search import (
    InstrumentSearchScope,
    MarketInstrumentMatchRead,
    MarketInstrumentSearchRead,
    MarketListingBoardRead,
    SecurityNameDirectoryRead,
)
from app.schemas.market_stock_group import StockSearchItemRead, StockSearchRead
from app.schemas.market_structure import BoardIndexRead
from app.schemas.stock_listing import StockListingBoard

_CATALOG_SCHEMA = TypeAdapter(tuple[DatedSearchInstrument, ...])
type SearchDirectory = DailyDirectory[tuple[SearchInstrument, ...]]
_INDEX_ALIASES = {
    "000001.SH": ("上证综指", "沪指", "SZZS"),
    "399001.SZ": ("深证指数", "深成指", "SZCZ"),
    "000300.SH": ("HS300",),
    "399006.SZ": ("创业板指数", "CYBZ"),
    "881001.WI": ("Wind全A",),
}


def _read_directory(
    source: _Source, key: str, fetch: Callable[[], tuple[DatedSearchInstrument, ...]]
) -> DailyDirectory[tuple[DatedSearchInstrument, ...]] | None:
    try:
        return read_daily_directory(
            f"{_SERIES_CACHE}:daily-instruments:v1:{source.key}:{key}",
            _CATALOG_SCHEMA,
            fetch,
            allow_previous=True,
        )
    except (TushareProviderError, ValueError, TypeError, KeyError):
        return None


def _index_directory(
    source: _Source, market: str
) -> DailyDirectory[tuple[DatedSearchInstrument, ...]] | None:
    return _read_directory(
        source, f"index:{market}", lambda: market_index_directory(source.provider(), market)
    )


def _fund_directory(source: _Source) -> DailyDirectory[tuple[DatedSearchInstrument, ...]] | None:
    return _read_directory(source, "fund", lambda: market_fund_directory(source.provider()))


def read_index_directory(
    source: _Source, market: str, day: date, *, category: str | None = None
) -> SearchDirectory | None:
    snapshot = _index_directory(source, market)
    if snapshot is None:
        return None
    return DailyDirectory(
        snapshot.day,
        tuple(
            row
            for row in active_market_instruments(snapshot.value, day)
            if category is None or row.category == category
        ),
    )


def _stock_search_section(source: _Source, today: date) -> SearchDirectory | None:
    try:
        snapshot = read_market_listing_directory(source, allow_previous=True)
    except (TushareProviderError, ValueError, TypeError, KeyError):
        return None
    if snapshot is None:
        return None
    return DailyDirectory(snapshot.day, listed_stock_instruments(snapshot.value, today))


_LISTING_BOARD_NAMES = {
    StockListingBoard.MAIN: "主板",
    StockListingBoard.STAR: "科创板",
    StockListingBoard.CHINEXT: "创业板",
    StockListingBoard.BEIJING: "北交所",
}

# 按发布方的指数用途绑定。上市股票名单仍由上市目录确定。
_LISTING_BOARD_BENCHMARKS = {
    StockListingBoard.STAR: ("000681.SH", "科创价格指数"),
    StockListingBoard.CHINEXT: ("399102.SZ", "创业板综合指数"),
    StockListingBoard.BEIJING: ("899050.BJ", "北证50成份指数"),
}


def listing_board_index(board: StockListingBoard) -> BoardIndexRead:
    if benchmark := _LISTING_BOARD_BENCHMARKS.get(board):
        symbol, name = benchmark
        return BoardIndexRead(
            kind="published",
            symbol=symbol,
            name=name,
            relationship="represents_board",
        )
    return BoardIndexRead(
        kind="calculated",
        symbol=f"BOARD-LISTING-{board.upper()}",
        name=f"{_LISTING_BOARD_NAMES[board]}自编指数",
    )


def listing_board_members(source: _Source, board: StockListingBoard) -> SearchDirectory | None:
    snapshot = _stock_search_section(source, now_china().date())
    if snapshot is None:
        return None
    return DailyDirectory(
        snapshot.day,
        tuple(
            row for row in snapshot.value if stock_listing_board(row.symbol, row.category) == board
        ),
    )


def read_listing_board(
    board: StockListingBoard,
    keyword: str,
    limit: int,
    offset: int,
) -> MarketListingBoardRead:
    source = _enabled_source()
    if source is None:
        return MarketListingBoardRead(status="unconfigured", items=[])
    snapshot = listing_board_members(source, board)
    if snapshot is None:
        return MarketListingBoardRead(status="unavailable", items=[])
    search = keyword.strip().casefold()
    matching = sorted(
        (
            row
            for row in snapshot.value
            if not search or search in row.symbol.casefold() or search in row.name.casefold()
        ),
        key=lambda row: row.symbol,
    )
    return MarketListingBoardRead(
        status="ok" if snapshot.day == market_directory_day() else "partial",
        catalog_date=snapshot.day,
        source_id=source.source_id,
        source_revision=source.source_revision,
        total=len(matching),
        board_index=listing_board_index(board),
        items=[
            MarketInstrumentMatchRead(
                kind="stock", symbol=row.symbol, name=row.name, listing_board=board
            )
            for row in matching[offset : offset + limit]
        ],
    )


def refresh_instrument_directories(source: _Source) -> None:
    """预热搜索和题材共用的每日目录。"""
    try:
        read_market_listing_directory(source, allow_previous=True)
    except (TushareProviderError, ValueError, TypeError, KeyError):
        pass
    _fund_directory(source)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tuple(pool.map(partial(_index_directory, source), INDEX_SEARCH_MARKETS))


def search_market_instruments(
    keyword: str, scope: InstrumentSearchScope
) -> MarketInstrumentSearchRead:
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

    def funds(configured: _Source) -> SearchDirectory | None:
        snapshot = _fund_directory(configured)
        if snapshot is None:
            return None
        return DailyDirectory(snapshot.day, active_market_instruments(snapshot.value, today))

    loads: list[Callable[[], SearchDirectory | None]] = []
    if source is not None:
        if scope in {"all", "stock"}:
            loads.append(partial(_stock_search_section, source, today))
        if scope in {"all", "fund"}:
            loads.append(partial(funds, source))
        if scope in {"all", "index"}:
            loads.extend(
                partial(read_index_directory, source, market, today)
                for market in INDEX_SEARCH_MARKETS
            )

    if len(loads) == 1:
        sections = [loads[0]()]
    elif loads:
        with ThreadPoolExecutor(max_workers=6) as pool:
            sections = list(pool.map(lambda load: load(), loads))
    else:
        sections = []

    # 保留页面的常用名称，同时保留来源的全称与分类用于查找。
    catalog = []
    excluded = beijing_only_boards(source) if source and scope in {"all", "index"} else set()
    for section in sections:
        for item in section.value if section is not None else ():
            if item.kind == "stock" and is_beijing_stock(item.symbol):
                continue
            if item.kind == "index" and (
                is_beijing_exchange_index(item.symbol) or item.symbol in excluded
            ):
                continue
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
    version = market_directory_day()
    if all(section is not None and section.day == version for section in sections):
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


def read_security_names() -> SecurityNameDirectoryRead:
    source = _enabled_source()
    if source is None:
        return SecurityNameDirectoryRead(status="unconfigured", names={})
    try:
        stocks = read_market_listing_directory(source, allow_previous=True)
    except (TushareProviderError, ValueError, TypeError, KeyError):
        stocks = None
    funds = _fund_directory(source)
    # 回放需要已退市证券。仅提供身份标签，不据此判断当日是否可交易。
    names: dict[str, str] = {}
    fund_symbols: set[str] = set()
    ambiguous: set[str] = set()
    today = now_china().date()
    for catalog in (stocks, funds):
        if catalog is None:
            continue
        for row in catalog.value:
            if row.listed_on and row.listed_on > today:
                continue
            item = row.instrument if hasattr(row, "instrument") else row
            symbol, name = item.symbol, (item.name or "").strip()
            if not symbol.endswith((".SH", ".SZ")) or not name or name in (symbol, symbol[:6]):
                continue
            if symbol in names and names[symbol] != name:
                ambiguous.add(symbol)
            if catalog is funds:
                fund_symbols.add(symbol)
            names[symbol] = name
    for symbol in ambiguous:
        names.pop(symbol)
    current = stocks and funds and stocks.day == funds.day == market_directory_day()
    return SecurityNameDirectoryRead(
        status="unavailable" if not names else "ok" if current and not ambiguous else "partial",
        source_id=source.source_id,
        source_revision=source.source_revision,
        stock_date=stocks.day if stocks else None,
        fund_date=funds.day if funds else None,
        fund_symbols=sorted(fund_symbols - ambiguous),
        names=names,
    )
