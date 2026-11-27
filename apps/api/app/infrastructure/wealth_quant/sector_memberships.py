"""复用行业成交结构和板块监测的申万历史有效区间。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership
from wealth_quant.providers.tushare.market_industries import shenwan_level_one, shenwan_memberships

from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _read_cache,
    _Source,
    _write_cache,
)

_NAMES = TypeAdapter(dict[str, str])
_MEMBERSHIPS = TypeAdapter(tuple[IndustryMembership, ...])


def shenwan_catalog(source: _Source, day: date) -> dict[str, str]:
    key = f"{_SERIES_CACHE}:shenwan:v1:{source.key}:{day}:catalog"
    result = _read_cache(key, _NAMES)
    if result is not None:
        return result
    result = shenwan_level_one(source.provider())
    _write_cache(key, _NAMES.dump_json(result), 86_400)
    return result


def shenwan_history(
    source: _Source, day: date, names: dict[str, str]
) -> tuple[IndustryMembership, ...]:
    key = f"{_SERIES_CACHE}:shenwan:v1:{source.key}:{day}:membership"
    result = _read_cache(key, _MEMBERSHIPS)
    if result is not None:
        return result
    start = day - timedelta(days=45)

    def load(code: str) -> tuple[IndustryMembership, ...]:
        return shenwan_memberships(source.provider(), code, start, day)

    with ThreadPoolExecutor(max_workers=4) as pool:
        result = tuple(item for part in pool.map(load, names) for item in part)
    _write_cache(key, _MEMBERSHIPS.dump_json(result), 345_600)
    return result
