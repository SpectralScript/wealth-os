"""按中国时区共享市场对象的每日目录版本。"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from wealth_quant.providers.tushare import TushareProviderError

from app.core.time import ensure_china_timezone, now_china
from app.infrastructure.wealth_quant.market_cache import (
    _read_cache,
    _write_cache,
    read_cache_batch,
    refresh_lock,
)

MARKET_DIRECTORY_REFRESH_HOUR = 19
DIRECTORY_RETENTION = 4 * 86_400
_RETRY_SECONDS = 3_600
_RETRY = TypeAdapter(bool)


@dataclass(frozen=True, slots=True)
class DailyDirectory[T]:
    day: date
    value: T


def market_directory_day(now: datetime | None = None) -> date:
    local = ensure_china_timezone(now) if now is not None else now_china()
    return (local - timedelta(hours=MARKET_DIRECTORY_REFRESH_HOUR)).date()


def read_daily_directory[T](
    key: str,
    schema: TypeAdapter[T],
    fetch: Callable[[], T],
    *,
    day: date | None = None,
    allow_previous: bool = False,
) -> DailyDirectory[T] | None:
    """同一来源目录每个日版本只发布一次，失败后按退避周期恢复。"""
    day = day or market_directory_day()
    current_key = f"{key}:{day}"
    retry_key = f"{current_key}:retry"
    value = _read_cache(current_key, schema)
    if value is not None:
        return DailyDirectory(day, value)

    def previous() -> DailyDirectory[T] | None:
        if not allow_previous:
            return None
        days = [day - timedelta(days=offset) for offset in range(1, 4)]
        keys = [f"{key}:{earlier}" for earlier in days]
        cached = read_cache_batch(keys, schema)
        return next(
            (
                DailyDirectory(earlier, cached[item])
                for earlier, item in zip(days, keys, strict=True)
                if item in cached
            ),
            None,
        )

    if _read_cache(retry_key, _RETRY):
        return previous()
    with refresh_lock(key, timeout=120, wait=6, allow_uncached=False) as acquired:
        value = _read_cache(current_key, schema)
        if value is not None:
            return DailyDirectory(day, value)
        if not acquired or _read_cache(retry_key, _RETRY):
            return previous()
        try:
            value = fetch()
        except (TushareProviderError, RedisError, ValueError, TypeError, KeyError):
            _write_cache(retry_key, "true", _RETRY_SECONDS)
            fallback = previous()
            if fallback is not None:
                return fallback
            raise
        _write_cache(current_key, schema.dump_json(value), DIRECTORY_RETENTION)
        return DailyDirectory(day, value)
