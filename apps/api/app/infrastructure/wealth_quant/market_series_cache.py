"""按行情来源和自然月复用已验证的标的日线覆盖。"""

from calendar import monthrange
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import cast
from zlib import compress, decompress
from zlib import error as CompressionError

from pydantic import BaseModel, ValidationError
from redis.exceptions import RedisError

from app.infrastructure.wealth_quant.market_cache import _cache, _write_cache, refresh_lock
from app.schemas.market_monitor import MarketMonitorBar, MarketMonitorSeries

_HISTORY_TTL = 86_400 * 30
_RECENT_TTL = 240
_CONFIRMED_TTL = 21_600
_FAILURE_TTL = 45
_RECENT_DAYS = 7
_MAX_FETCH_DAYS = 1826


class _Month(BaseModel):
    through: date
    checked_at: datetime
    rows: list[MarketMonitorBar]


def _month_ranges(start: date, end: date, today: date) -> list[tuple[date, date, date]]:
    month = start.replace(day=1)
    result = []
    while month <= end:
        month_end = month.replace(day=monthrange(month.year, month.month)[1])
        result.append((month, min(month_end, end), min(month_end, today)))
        month = month_end + timedelta(days=1)
    return result


def _read_months(keys: list[str]) -> dict[str, _Month]:
    try:
        values = cast(list[bytes | None], _cache().mget(keys))
    except RedisError:
        return {}
    result = {}
    for key, value in zip(keys, values, strict=True):
        if value:
            try:
                part = _Month.model_validate_json(decompress(value))
            except (CompressionError, ValidationError):
                continue
            month = key.rsplit(":", 1)[-1]
            if (
                part.checked_at.tzinfo is not None
                and part.through.strftime("%Y-%m") == month
                and all(
                    row.trade_date.strftime("%Y-%m") == month and row.trade_date <= part.through
                    for row in part.rows
                )
            ):
                result[key] = part
    return result


def _fresh(part: _Month, needed: date, now: datetime) -> bool:
    if part.through < needed:
        return False
    if needed < now.date() - timedelta(days=_RECENT_DAYS):
        return True
    latest = part.rows[-1].trade_date if part.rows else None
    confirmed = (
        latest is not None
        and latest >= needed
        and (latest < part.checked_at.date() or part.checked_at.hour >= 17)
    )
    lifetime = _CONFIRMED_TTL if confirmed else _RECENT_TTL
    return now - part.checked_at < timedelta(seconds=lifetime)


def read_daily_series(
    result: MarketMonitorSeries,
    namespace: str,
    start: date,
    end: date,
    now: datetime,
    fetch: Callable[[date, date], list[MarketMonitorBar] | None],
) -> MarketMonitorSeries:
    ranges = _month_ranges(start, end, now.date())
    keys = [f"{namespace}:{month:%Y-%m}" for month, _, _ in ranges]
    parts = _read_months(keys)

    def missing() -> list[tuple[str, date, date]]:
        gaps = []
        recent_start = now.date() - timedelta(days=_RECENT_DAYS)
        for key, (month, needed, stop) in zip(keys, ranges, strict=True):
            part = parts.get(key)
            if part is None:
                gaps.append((key, month, stop))
            elif not _fresh(part, needed, now):
                # 复查仍可能变化的尾段，同时补齐缓存覆盖日之后的缺口。
                first = max(month, min(recent_start, part.through + timedelta(days=1)))
                gaps.append((key, first, stop))
        return gaps

    def response(*, delayed: bool) -> MarketMonitorSeries:
        rows = [
            row
            for key in keys
            if key in parts
            for row in parts[key].rows
            if start <= row.trade_date <= end
        ]
        status = ("delayed" if rows else "unavailable") if delayed else ("ok" if rows else "empty")
        return result.model_copy(update={"status": status, "rows": rows})

    if not missing():
        return response(delayed=False)

    with refresh_lock(namespace, timeout=120) as acquired:
        parts.update(_read_months(keys))
        gaps = missing()
        if not gaps:
            return response(delayed=False)
        if not acquired:
            return response(delayed=True)
        try:
            failures = cast(
                list[bytes | None], _cache().mget([f"{key}:retry" for key, _, _ in gaps])
            )
        except RedisError:
            failures = [None] * len(gaps)
        # 同一源请求批量填补连续缺月，已命中的月份不再随窗口重复下载。
        batches: list[list[tuple[str, date, date]]] = []
        for gap, failed in zip(gaps, failures, strict=True):
            if failed:
                continue
            if (
                batches
                and batches[-1][-1][2] + timedelta(days=1) == gap[1]
                and (gap[2] - batches[-1][0][1]).days < _MAX_FETCH_DAYS
            ):
                batches[-1].append(gap)
            else:
                batches.append([gap])
        for batch in batches:
            first, last = batch[0][1], batch[-1][2]
            rows = fetch(first, last)
            if rows is None:
                for key, _, _ in batch:
                    _write_cache(f"{key}:retry", "1", _FAILURE_TTL)
                continue
            by_month: dict[date, list[MarketMonitorBar]] = {}
            for row in rows:
                by_month.setdefault(row.trade_date.replace(day=1), []).append(row)
            for key, begin, through in batch:
                month_rows = by_month.get(begin.replace(day=1), [])
                previous = parts[key].rows if key in parts else []
                refreshed_dates = {row.trade_date for row in month_rows}
                if any(
                    row.trade_date >= begin and row.trade_date not in refreshed_dates
                    for row in previous
                ):
                    # 供应商暂时少返回已知交易日时保留上次完整记录。
                    _write_cache(f"{key}:retry", "1", _FAILURE_TTL)
                    continue
                part = _Month(
                    through=through,
                    checked_at=now,
                    rows=[row for row in previous if row.trade_date < begin] + month_rows,
                )
                parts[key] = part
                _write_cache(key, compress(part.model_dump_json().encode()), _HISTORY_TTL)
        return response(delayed=bool(missing()))
