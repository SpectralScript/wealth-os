"""复用同一每日申万目录及带生效日期的历史成分。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership
from wealth_quant.providers.tushare.market_industries import (
    ShenwanIndustry,
    ShenwanStockMembership,
    ShenwanSubindustry,
    clip_shenwan_memberships,
    shenwan_level_one_directory,
    shenwan_level_two,
    shenwan_stock_membership_history,
)

from app.infrastructure.managed_tushare import ManagedTushareSource as _Source
from app.infrastructure.wealth_quant.market_directory_cache import read_daily_directory
from app.infrastructure.wealth_quant.market_monitor import _SERIES_CACHE

_LEVEL_ONE = TypeAdapter(tuple[ShenwanIndustry, ...])
_LEVEL_TWO = TypeAdapter(tuple[ShenwanSubindustry, ...])
_MEMBERS = TypeAdapter(tuple[ShenwanStockMembership, ...])


def _read_shenwan_level_one(source: _Source) -> tuple[ShenwanIndustry, ...]:
    snapshot = read_daily_directory(
        f"{_SERIES_CACHE}:daily-shenwan:v1:{source.key}:level-one",
        _LEVEL_ONE,
        lambda: shenwan_level_one_directory(source.provider()),
    )
    if snapshot is None:
        raise ValueError("当日申万一级行业目录暂不可用。")
    return snapshot.value


def shenwan_catalog(source: _Source) -> dict[str, str]:
    return {row.code: row.name for row in _read_shenwan_level_one(source)}


def read_shenwan_level_two(source: _Source) -> tuple[ShenwanSubindustry, ...]:
    def fetch() -> tuple[ShenwanSubindustry, ...]:
        parents = {row.classification_code: row.code for row in _read_shenwan_level_one(source)}
        return shenwan_level_two(source.provider(), parents=parents)

    snapshot = read_daily_directory(
        f"{_SERIES_CACHE}:daily-shenwan:v1:{source.key}:level-two", _LEVEL_TWO, fetch
    )
    if snapshot is None:
        raise ValueError("当日申万二级行业目录暂不可用。")
    return snapshot.value


def read_shenwan_memberships(source: _Source, parent: str) -> tuple[ShenwanStockMembership, ...]:
    snapshot = read_daily_directory(
        f"{_SERIES_CACHE}:daily-shenwan:v1:{source.key}:members:{parent}",
        _MEMBERS,
        lambda: shenwan_stock_membership_history(source.provider(), parent),
    )
    if snapshot is None:
        raise ValueError("当日申万股票行业归属暂不可用。")
    return snapshot.value


def shenwan_history(
    source: _Source,
    day: date,
    names: dict[str, str],
    *,
    from_date: date | None = None,
) -> tuple[IndustryMembership, ...]:
    start = from_date or day - timedelta(days=45)

    def load(code: str) -> tuple[IndustryMembership, ...]:
        history = {
            IndustryMembership(row.symbol, row.level_one, row.effective_from, row.effective_to)
            for row in read_shenwan_memberships(source, code)
        }
        return clip_shenwan_memberships(history, start, day)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return tuple(item for part in pool.map(load, names) for item in part)
