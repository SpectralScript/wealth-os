"""通过受管 TuShare 数据投影申万目录、A 股归属和二级指数行情。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import partial
from re import fullmatch
from typing import TYPE_CHECKING, Literal

from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership, industry_assignments
from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError
from wealth_quant.providers.tushare.market_industries import ShenwanStockMembership

from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_cache import (
    _read_cache,
    _write_cache,
    read_cache_batch,
)
from app.infrastructure.wealth_quant.market_directory_cache import (
    DIRECTORY_RETENTION,
    market_directory_day,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _market_series,
    read_market_listings,
)
from app.infrastructure.wealth_quant.sector_memberships import (
    read_shenwan_level_two,
    read_shenwan_memberships,
    shenwan_catalog,
)
from app.schemas.market_industry_directory import (
    IndustryLevelTwoRead,
    MarketIndustryDirectoryRead,
    StockIndustryDirectoryRow,
    StockIndustryRead,
)

if TYPE_CHECKING:
    from wealth_quant.providers.tushare.market_monitor import EquityListing

_TTL = 86_400
_RETRY = 180
_L2_PRICE_BATCH = 12
_DIRECTORY = TypeAdapter(MarketIndustryDirectoryRead)
_CLOSES = TypeAdapter(dict[date, float])
type IndustryDirectoryFailure = Literal["unavailable", "permission"]

_FAILURE: TypeAdapter[IndustryDirectoryFailure] = TypeAdapter(IndustryDirectoryFailure)


def _namespace(source: ManagedTushareSource) -> str:
    return f"{_SERIES_CACHE}:shenwan:hierarchy:v1:{source.key}"


def read_subindustries(source: ManagedTushareSource) -> dict[str, IndustryLevelTwoRead]:
    return {
        row.code: IndustryLevelTwoRead.model_validate(row) for row in read_shenwan_level_two(source)
    }


def _build_directory(
    day: date,
    level_one: dict[str, str],
    level_two: dict[str, IndustryLevelTwoRead],
    history: tuple[ShenwanStockMembership, ...],
    listings: tuple[EquityListing, ...],
    *,
    complete: bool,
) -> MarketIndustryDirectoryRead:
    primary = industry_assignments(
        day,
        tuple(
            IndustryMembership(row.symbol, row.level_one, row.effective_from, row.effective_to)
            for row in history
        ),
    )
    secondary = industry_assignments(
        day,
        tuple(
            IndustryMembership(row.symbol, child.code, row.effective_from, row.effective_to)
            for row in history
            if row.level_two is not None
            and (child := level_two.get(row.level_two)) is not None
            and child.parent_code == primary.get(row.symbol) == row.level_one
        ),
    )
    return MarketIndustryDirectoryRead(
        as_of=day,
        status="ok" if complete else "partial",
        level_one=level_one,
        level_two=level_two,
        stocks={
            row.symbol: StockIndustryDirectoryRow(
                name=row.name or row.symbol,
                level_one=primary.get(row.symbol),
                level_two=secondary.get(row.symbol),
            )
            for row in sorted(listings, key=lambda item: item.symbol)
            if row.listed_on <= day
            and (row.delisted_on is None or day < row.delisted_on)
            and fullmatch(r"(?!900\d{3}\.SH$|2\d{5}\.SZ$)\d{6}\.(SH|SZ|BJ)", row.symbol)
        },
    )


def refresh_industry_directories(
    source: ManagedTushareSource, target: date, earlier: date, level_one: dict[str, str]
) -> tuple[MarketIndustryDirectoryRead, MarketIndustryDirectoryRead]:
    namespace = _namespace(source)
    catalog_day = market_directory_day()
    days = tuple(dict.fromkeys((target, earlier, catalog_day)))
    keys = {day: f"{namespace}:directory:{catalog_day}:{day}" for day in days}
    cached = read_cache_batch(list(keys.values()), _DIRECTORY)
    directories = {day: cached[key] for day, key in keys.items() if key in cached}
    missing = [day for day in days if day not in directories]
    if not missing:
        return directories[target], directories[earlier]

    try:
        level_two = read_subindustries(source)
        listings = read_market_listings(source)
    except TushareProviderError as error:
        status: IndustryDirectoryFailure = (
            "permission" if error.kind == TushareErrorKind.PERMISSION else "unavailable"
        )
        _write_cache(f"{namespace}:failure:{catalog_day}", _FAILURE.dump_json(status), _RETRY)
        raise
    except (KeyError, TypeError, ValueError):
        _write_cache(
            f"{namespace}:failure:{catalog_day}", _FAILURE.dump_json("unavailable"), _RETRY
        )
        raise

    def load(parent: str) -> tuple[ShenwanStockMembership, ...] | None:
        try:
            return read_shenwan_memberships(source, parent)
        except (TushareProviderError, KeyError, TypeError, ValueError):
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        parts = tuple(pool.map(load, level_one))
    complete = len(level_one) == 31 and all(part is not None for part in parts)
    history = tuple(row for part in parts if part is not None for row in part)
    for day in missing:
        directory = _build_directory(
            day, level_one, level_two, history, listings, complete=complete
        )
        directories[day] = directory
        _write_cache(
            keys[day], _DIRECTORY.dump_json(directory), DIRECTORY_RETENTION if complete else _RETRY
        )
    if complete:
        _write_cache(
            f"{namespace}:latest",
            _DIRECTORY.dump_json(directories[catalog_day]),
            DIRECTORY_RETENTION,
        )
    return directories[target], directories[earlier]


def refresh_market_industry_directory() -> None:
    source = enabled_tushare_source()
    if source is None:
        return
    try:
        day = market_directory_day()
        refresh_industry_directories(source, day, day, shenwan_catalog(source))
    except (TushareProviderError, KeyError, TypeError, ValueError):
        return


def read_industry_directory(
    source: ManagedTushareSource, day: date | None = None
) -> MarketIndustryDirectoryRead:
    catalog_day = market_directory_day()
    namespace = _namespace(source)
    directory = _read_cache(f"{namespace}:directory:{catalog_day}:{day or catalog_day}", _DIRECTORY)
    if directory is not None and directory.status == "ok":
        return directory
    latest = _read_cache(f"{namespace}:latest", _DIRECTORY)
    if latest is not None and (day is None or latest.as_of == day):
        return latest.model_copy(update={"status": "partial"})
    if directory is not None:
        return directory
    status = _read_cache(f"{namespace}:failure:{catalog_day}", _FAILURE)
    return MarketIndustryDirectoryRead(status=status or "loading")


def read_market_industry_directory() -> MarketIndustryDirectoryRead:
    source = enabled_tushare_source()
    return (
        read_industry_directory(source)
        if source
        else MarketIndustryDirectoryRead(status="unconfigured")
    )


def stock_industry(directory: MarketIndustryDirectoryRead, symbol: str) -> StockIndustryRead:
    row = directory.stocks.get(symbol)
    one, two = (row.level_one, row.level_two) if row else (None, None)
    child = directory.level_two.get(two) if two else None
    return StockIndustryRead(
        as_of=directory.as_of,
        status="ok"
        if one and two
        else "loading"
        if directory.status == "loading"
        else "partial"
        if one or directory.status in {"partial", "unavailable", "permission"}
        else "unclassified",
        level_one=one,
        level_two=two,
        level_one_name=directory.level_one.get(one) if one else None,
        level_two_name=child.name if child else None,
    )


def directory_members(
    directory: MarketIndustryDirectoryRead, *, level: Literal[1, 2]
) -> dict[str, set[str]]:
    members: dict[str, set[str]] = {}
    for symbol, row in directory.stocks.items():
        code = row.level_one if level == 1 else row.level_two
        if code is not None:
            members.setdefault(code, set()).add(symbol)
    return members


def refresh_subindustry_closes(
    source: ManagedTushareSource, codes: tuple[str, ...], start: date, target: date
) -> tuple[dict[str, dict[date, float]], bool]:
    namespace = f"{_namespace(source)}:closes:{target}"
    keys = {code: f"{namespace}:{code}" for code in codes}
    cached = read_cache_batch(list(keys.values()), _CLOSES)
    closes = {code: cached[key] for code, key in keys.items() if key in cached}
    pending = [code for code in codes if code not in closes]
    batch = pending[:_L2_PRICE_BATCH]
    with ThreadPoolExecutor(max_workers=4) as pool:
        fetch = partial(_market_series, kind="index", start=start, end=target, source=source)
        for series in pool.map(fetch, batch):
            prices = {bar.trade_date: bar.close for bar in series.rows}
            closes[series.symbol] = prices
            ttl = _TTL if target in prices else 900
            _write_cache(keys[series.symbol], _CLOSES.dump_json(prices), ttl)
    return closes, len(pending) > len(batch)
