"""从市场监测的交易日行情缓存构建成交活跃度快照。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, timedelta
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from redis.lock import Lock

from app.core.time import now_china
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff, read_equal_history
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _cache,
    _enabled_source,
    _market_series,
    _read_cache,
    _write_cache,
    decode_equity_session,
    equity_session_key,
    read_equity_session,
)
from app.infrastructure.wealth_quant.sector_memberships import shenwan_catalog, shenwan_history
from app.schemas.market_activity import (
    IndustryActivityRead,
    MarketActivityPointRead,
    MarketActivityRead,
    MarketActivityStatus,
)

if TYPE_CHECKING:
    from wealth_quant.providers.tushare.market_monitor import EquityMarketSession

    from app.infrastructure.wealth_quant.market_monitor import _Source

_VISIBLE = 60
_BATCH_SIZE = 16
_SCHEMA = TypeAdapter(MarketActivityRead)
_INDUSTRY_SCHEMA = TypeAdapter(IndustryActivityRead)


def _empty(status: MarketActivityStatus) -> MarketActivityRead:
    return MarketActivityRead(status=status, industry_status=status, trading_days=[], rows=[])


def _key(source: _Source) -> str:
    return f"{_SERIES_CACHE}:activity:v1:{source.key}"


def read_market_activity() -> tuple[MarketActivityRead, bool]:
    source = _enabled_source()
    if source is None:
        return _empty("unconfigured"), False
    namespace = _key(source)
    latest = _read_cache(f"{namespace}:snapshot", _SCHEMA)
    try:
        fresh = bool(_cache().exists(f"{namespace}:fresh:{market_data_cutoff()}"))
        running = bool(_cache().exists(f"{namespace}:fill"))
    except RedisError:
        return latest or _empty("unavailable"), False
    if latest and fresh:
        return latest, False
    snapshot = latest or _empty("loading")
    if latest and latest.status != "loading" and not running:
        snapshot = snapshot.model_copy(update={"status": "loading"})
    return snapshot, not running and not fresh


def refresh_market_activity() -> None:
    from wealth_quant.features.market_activity import (
        VR_LOOKBACK,
        VR_PERCENTILE_LOOKBACK,
        market_activity_series,
    )
    from wealth_quant.providers.tushare import TushareProviderError

    source = _enabled_source()
    if source is None:
        return
    namespace = _key(source)
    equity_namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    end = market_data_cutoff()
    fresh_key = f"{namespace}:fresh:{end}"
    snapshot_key = f"{namespace}:snapshot"
    lock = Lock(_cache(), f"{namespace}:fill", timeout=180, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(fresh_key):
            return
        calendar = _activity_dates(source, end)
        dates = calendar[-(_VISIBLE + VR_LOOKBACK + VR_PERCENTILE_LOOKBACK) :]
        if not dates:
            raise ValueError("市场活跃度暂缺交易日历。")
        keys = [equity_session_key(equity_namespace, day) for day in dates]
        raw = cast(list[bytes | None], _cache().mget(keys))
        sessions: dict[date, EquityMarketSession] = {}
        for day, value in zip(dates, raw, strict=True):
            sample = decode_equity_session(value)
            if sample and sample.trade_date == day and sample.amounts_cny is not None:
                sessions[day] = sample
        missing = [day for day in reversed(dates) if day not in sessions]
        failed_keys = [f"{namespace}:pending:{day}" for day in missing]
        blocked = cast(list[bytes | None], _cache().mget(failed_keys)) if failed_keys else []
        ready = [day for day, failed in zip(missing, blocked, strict=True) if not failed]
        for day, sample in _load_amounts(namespace, equity_namespace, source, ready[:_BATCH_SIZE]):
            if sample is not None:
                sessions[day] = sample

        series = _market_series("000985.CSI", "index", end - timedelta(days=420), end, source)
        benchmark = {
            bar.trade_date: bar.close / bar.previous_close - 1
            for bar in series.rows
            if bar.previous_close is not None and bar.previous_close > 0
        }
        points = market_activity_series(dates, sessions, benchmark)
        visible = dates[-_VISIBLE:]
        status: MarketActivityStatus = (
            "ok"
            if len(sessions) == len(dates)
            else "loading"
            if len(ready) > _BATCH_SIZE
            else "incomplete"
            if points
            else "unavailable"
        )
        previous = _read_cache(snapshot_key, _SCHEMA)
        last = points[-1].trade_date if points else None
        industry, industry_status = _read_industry(namespace, last)
        if (
            industry is None
            and previous
            and previous.industry
            and previous.industry.trade_date == last
        ):
            industry = previous.industry
        snapshot = MarketActivityRead(
            status=status,
            industry_status=industry_status,
            industry=industry,
            target_date=dates[-1],
            trading_days=list(visible),
            rows=[
                MarketActivityPointRead.model_validate(point)
                for point in points
                if point.trade_date >= visible[0]
            ],
        )
        _write_cache(snapshot_key, snapshot.model_dump_json(), 345_600)

        if last is not None and industry_status == "loading":
            industry, industry_status = _load_industry(namespace, source, dates, sessions, last)
            snapshot = snapshot.model_copy(
                update={"industry": industry, "industry_status": industry_status}
            )
            _write_cache(snapshot_key, snapshot.model_dump_json(), 345_600)

        if status != "loading":
            complete = status == "ok" and industry_status == "ok" and dates[-1] in benchmark
            _write_cache(fresh_key, "1", 86_400 if complete else 90)
    except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
        previous = _read_cache(snapshot_key, _SCHEMA)
        snapshot = (
            previous.model_copy(update={"status": "incomplete"})
            if previous
            else _empty("unavailable")
        )
        _write_cache(snapshot_key, snapshot.model_dump_json(), 345_600)
        _write_cache(fresh_key, "1", 60)
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def _activity_dates(source: _Source, end: date) -> tuple[date, ...]:
    from wealth_quant.providers.tushare.market_monitor import market_open_dates

    start = end - timedelta(days=420)
    calendar_key = f"{_SERIES_CACHE}:calendar:{source.key}:{start}:{end}"
    schema = TypeAdapter(tuple[date, ...])
    cached = _read_cache(calendar_key, schema)
    if cached:
        return cached
    history = read_equal_history(source.key)
    if history and history.dates and end - history.dates[-1] <= timedelta(days=3):
        # 仍须核验今天是否已经新增交易日，旧历史不能延后刷新。
        tail = (
            market_open_dates(source.provider(), history.dates[-1] + timedelta(days=1), end)
            if end > history.dates[-1]
            else ()
        )
        return history.dates + tail
    result = market_open_dates(source.provider(), start, end)
    _write_cache(calendar_key, schema.dump_json(result), 86_400)
    return result


def _load_amounts(
    namespace: str,
    equity_namespace: str,
    source: _Source,
    batch: list[date],
) -> list[tuple[date, EquityMarketSession | None]]:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import EquityListing, market_equity_listings

    if not batch:
        return []
    listing_schema = TypeAdapter(tuple[EquityListing, ...])
    listing_key = f"{equity_namespace}:listings:{now_china().date()}"
    listings = _read_cache(listing_key, listing_schema)
    if listings is None:
        listings = market_equity_listings(source.provider())
        _write_cache(listing_key, listing_schema.dump_json(listings), 86_400)

    def load(day: date) -> tuple[date, EquityMarketSession | None]:
        try:
            sample = read_equity_session(
                equity_namespace, day, source.provider(), listings, require_amounts=True
            )
            if sample.amounts_cny is not None:
                return day, sample
        except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
            pass
        _write_cache(f"{namespace}:pending:{day}", "1", 120)
        return day, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(load, batch))


def _read_industry(
    namespace: str, day: date | None
) -> tuple[IndustryActivityRead | None, MarketActivityStatus]:
    if day is None:
        return None, "loading"
    key = f"{namespace}:industry:{day}"
    cached = _read_cache(key, _INDUSTRY_SCHEMA)
    if cached:
        return cached, "ok"
    return None, "unavailable" if _cache().exists(f"{key}:pending") else "loading"


def _load_industry(
    namespace: str,
    source: _Source,
    dates: tuple[date, ...],
    sessions: dict[date, EquityMarketSession],
    last: date,
) -> tuple[IndustryActivityRead | None, MarketActivityStatus]:
    from wealth_quant.features.market_activity import INDUSTRY_HORIZON, industry_activity_snapshot
    from wealth_quant.providers.tushare import TushareProviderError

    days = tuple(day for day in dates if day <= last)[-2 * INDUSTRY_HORIZON :]
    if len(days) < 2 * INDUSTRY_HORIZON or not all(day in sessions for day in days):
        return None, "loading"
    key = f"{namespace}:industry:{last}"
    try:
        names = shenwan_catalog(source, last)
        memberships = shenwan_history(source, last, names)
        snapshot = industry_activity_snapshot(days, sessions, memberships, names)
        if snapshot is None or not snapshot.rows:
            raise ValueError("申万历史成员无法与当日成交额对齐。")
        result = IndustryActivityRead.model_validate(snapshot)
        _write_cache(key, result.model_dump_json(), 345_600)
        return result, "ok"
    except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
        _write_cache(f"{key}:pending", "1", 180)
        return None, "unavailable"
