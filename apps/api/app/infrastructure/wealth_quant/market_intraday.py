"""盘中定点采集与单独缓存。收盘引擎不读取这些观测。"""

from __future__ import annotations

from contextlib import suppress
from datetime import date, time, timedelta
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter, ValidationError
from redis.exceptions import RedisError
from redis.lock import Lock

from app.core.time import now_china
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _cache,
    _enabled_source,
    _read_cache,
    _write_cache,
    read_cached_equity_sessions,
)
from app.infrastructure.wealth_quant.sector_memberships import shenwan_catalog, shenwan_history
from app.schemas.market_intraday import (
    IntradayCheckpointStatus,
    MarketIntradayCheckpointRead,
    MarketIntradayPointRead,
    MarketIntradayRead,
)

if TYPE_CHECKING:
    from wealth_quant.features.market_activity import IndustryMembership
    from wealth_quant.features.market_intraday import IntradayTurnover

    from app.infrastructure.wealth_quant.market_monitor import _Source

_CHECKPOINT = TypeAdapter(MarketIntradayCheckpointRead)
_DATES = TypeAdapter(tuple[date, ...])
_HISTORY_TTL = 86_400 * 180
INTRADAY_CHECKPOINTS = (time(10), time(11, 30), time(14, 30))


def _namespace(source: _Source) -> str:
    return f"{_SERIES_CACHE}:intraday:v1:{source.key}"


def _checkpoint_key(source: _Source, day: date, slot: str) -> str:
    return f"{_namespace(source)}:{day}:{slot}"


def _calendar(source: _Source, day: date) -> tuple[date, ...]:
    from wealth_quant.providers.tushare.market_monitor import market_open_dates

    key = f"{_namespace(source)}:calendar:{day}"
    cached = _read_cache(key, _DATES)
    if cached is not None:
        return cached
    dates = market_open_dates(source.provider(), day - timedelta(days=50), day)
    if not dates:
        raise ValueError("盘中观察缺少交易日历。")
    _write_cache(key, _DATES.dump_json(dates), 86_400)
    return dates


def read_market_intraday() -> tuple[MarketIntradayRead, bool]:
    from wealth_quant.features.market_intraday import intraday_minute
    from wealth_quant.providers.tushare import TushareProviderError

    now = now_china()
    day = now.date()
    source = _enabled_source()
    if source is None:
        return MarketIntradayRead(status="unconfigured", trade_date=day, checkpoints=()), False
    try:
        dates = _calendar(source, day)
        if day not in dates:
            return MarketIntradayRead(
                status="closed",
                trade_date=day,
                checkpoints=tuple(
                    MarketIntradayCheckpointRead(slot=slot.strftime("%H:%M"), status="closed")
                    for slot in INTRADAY_CHECKPOINTS
                ),
            ), False
        blocked = bool(_cache().exists(f"{_namespace(source)}:unverified:{day}"))
        current = intraday_minute(now)
        rows = []
        capture = False
        for slot in INTRADAY_CHECKPOINTS:
            label = slot.strftime("%H:%M")
            key = _checkpoint_key(source, day, label)
            cached = _read_cache(key, _CHECKPOINT)
            if cached:
                rows.append(cached)
            else:
                status: IntradayCheckpointStatus = (
                    "unverified"
                    if blocked and slot <= current
                    else "missing"
                    if slot < current
                    else "awaiting"
                )
                rows.append(MarketIntradayCheckpointRead(slot=label, status=status))
                capture = capture or (
                    slot == current and not blocked and not _cache().exists(f"{key}:fill")
                )
        return MarketIntradayRead(status="ready", trade_date=day, checkpoints=tuple(rows)), capture
    except (RedisError, TushareProviderError, ValueError, TypeError):
        return MarketIntradayRead(status="unavailable", trade_date=day, checkpoints=()), False


def _history(
    source: _Source, prior_days: tuple[date, ...], slot: str
) -> dict[date, IntradayTurnover]:
    from wealth_quant.features.market_activity import VR_LOOKBACK
    from wealth_quant.features.market_intraday import IntradayTurnover

    days = prior_days[-VR_LOOKBACK:]
    if not days:
        return {}
    keys = [_checkpoint_key(source, day, slot) for day in days]
    values = cast(list[bytes | None], _cache().mget(keys))
    history = {}
    for day, value in zip(days, values, strict=True):
        if value is None:
            continue
        with suppress(ValidationError):
            row = _CHECKPOINT.validate_json(value).point
            if (
                row
                and row.trade_date == day
                and row.observed_at.utcoffset() is not None
                and row.amount_cny is not None
            ):
                history[day] = IntradayTurnover(row.observed_at, row.amount_cny)
    return history


def refresh_market_intraday() -> None:
    """只在计划分钟采集，结果可独立回查且不会推进收盘状态。"""
    from wealth_quant.features.market_intraday import intraday_minute
    from wealth_quant.providers.tushare import TushareProviderError

    started = now_china()
    slot = intraday_minute(started)
    if slot not in INTRADAY_CHECKPOINTS:
        return
    source = _enabled_source()
    if source is None:
        return
    label, day = slot.strftime("%H:%M"), started.date()
    key = _checkpoint_key(source, day, label)
    stop_key = f"{_namespace(source)}:unverified:{day}"
    lock = Lock(_cache(), f"{key}:fill", timeout=90, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(key) or _cache().exists(stop_key):
            return
        dates = _calendar(source, day)
        if dates[-1:] != (day,):
            return
        point = _capture(source, day, slot, dates[:-1])
        if point:
            row = MarketIntradayCheckpointRead(slot=label, status="observed", point=point)
        else:
            row = MarketIntradayCheckpointRead(slot=label, status="missing")
        _write_cache(key, row.model_dump_json(), _HISTORY_TTL)
    except (TushareProviderError, RedisError, ValueError, TypeError, KeyError) as error:
        row = MarketIntradayCheckpointRead(slot=label, status="unverified")
        _write_cache(key, row.model_dump_json(), _HISTORY_TTL)
        if isinstance(error, TushareProviderError) and not error.retryable:
            _write_cache(stop_key, "1", 86_400)
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def _capture(
    source: _Source, day: date, slot: time, prior_days: tuple[date, ...]
) -> MarketIntradayPointRead | None:
    from wealth_quant.features.market_intraday import intraday_minute, market_intraday_point
    from wealth_quant.providers.tushare import TushareConfig, TushareProviderError
    from wealth_quant.providers.tushare.market_intraday import (
        read_intraday_suspensions,
        read_market_intraday_rows,
        verified_intraday_equity,
    )
    from wealth_quant.providers.tushare.market_monitor import EquityListing, market_equity_listings

    provider = TushareConfig(
        timeout_seconds=source.timeout,
        maximum_attempts=1,
        candidate_endpoints=("rt_k",),
    ).create_provider(token_provider=source, official_https=True)
    quotes = read_market_intraday_rows(provider)
    observed_at = now_china()
    if observed_at.date() != day or intraday_minute(observed_at) != slot:
        return None
    symbol_schema = TypeAdapter(tuple[EquityListing, ...])
    symbol_key = f"{_SERIES_CACHE}:equal:{source.key}:listings:{day}"
    listings = _read_cache(symbol_key, symbol_schema)
    if listings is None:
        listings = market_equity_listings(provider)
        _write_cache(symbol_key, symbol_schema.dump_json(listings), 86_400)
    session = verified_intraday_equity(
        quotes,
        observed_at=observed_at,
        listings=listings,
        suspended=read_intraday_suspensions(provider, observed_at),
    )
    names: dict[str, str] = {}
    memberships: tuple[IndustryMembership, ...] = ()
    with suppress(TushareProviderError, ValueError, TypeError, KeyError):
        names = shenwan_catalog(source, day)
        memberships = shenwan_history(source, day, names)
    point = market_intraday_point(
        observed_at=observed_at,
        session=session,
        prior_days=prior_days,
        daily_history=read_cached_equity_sessions(source, prior_days[-19:]),
        turnover_history=_history(source, prior_days, slot.strftime("%H:%M")),
        names=names,
        memberships=memberships,
    )
    return MarketIntradayPointRead.model_validate(point)
