"""复用行业成交结构和板块监测的申万历史有效区间。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from pydantic import TypeAdapter
from wealth_quant.features.market_activity import IndustryMembership
from wealth_quant.providers.tushare.market_industries import (
    clip_shenwan_memberships,
    shenwan_level_one,
    shenwan_membership_history,
)

from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _Source,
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
    source: _Source,
    day: date,
    names: dict[str, str],
    *,
    from_date: date | None = None,
) -> tuple[IndustryMembership, ...]:
    start = from_date or day - timedelta(days=45)

    def load(code: str) -> tuple[IndustryMembership, ...]:
        key = f"{_SERIES_CACHE}:shenwan:v2:{source.key}:members:{code}"
        result = _read_cache(key, _MEMBERSHIPS)
        if result is None:
            with refresh_lock(key) as acquired:
                result = _read_cache(key, _MEMBERSHIPS)
                if result is None:
                    if not acquired:
                        raise ValueError("申万行业成员正在更新，请稍后重试。")
                    result = shenwan_membership_history(source.provider(), code)
                    _write_cache(key, _MEMBERSHIPS.dump_json(result), 86_400)
        return clip_shenwan_memberships(result, start, day)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return tuple(item for part in pool.map(load, names) for item in part)
