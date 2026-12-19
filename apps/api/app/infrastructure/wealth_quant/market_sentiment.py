"""市场情绪快照和交易日输入的分批缓存。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date
from typing import TYPE_CHECKING, cast
from zlib import compress, decompress
from zlib import error as CompressionError

from pydantic import TypeAdapter, ValidationError
from redis.exceptions import RedisError
from redis.lock import Lock

from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_activity import _activity_dates
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import (
    _cache,
    _read_cache,
    _write_cache,
    cached_projection,
    refresh_lock,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    read_equity_session,
    read_market_listings,
)
from app.schemas.market_sentiment import (
    MarketSentimentPointRead,
    MarketSentimentRead,
    MarketSentimentStatus,
)

if TYPE_CHECKING:
    from wealth_quant.features.market_sentiment import SentimentSession
    from wealth_quant.providers.tushare.market_monitor import EquityMarketSession

    from app.infrastructure.managed_tushare import ManagedTushareSource as _Source

_VISIBLE = 30
_BATCH = 10
_SCHEMA = TypeAdapter(MarketSentimentRead)
_WARNING_CODES = TypeAdapter(set[str])


def _empty(status: MarketSentimentStatus) -> MarketSentimentRead:
    return MarketSentimentRead(status=status, rows=[], trading_days=[])


def _key(source: _Source) -> str:
    return f"{_SERIES_CACHE}:sentiment:v1:{source.key}"


def read_market_sentiment() -> tuple[MarketSentimentRead, bool]:
    source = _enabled_source()
    if source is None:
        return _empty("unconfigured"), False
    key = _key(source)
    snapshot = _read_cache(f"{key}:snapshot", _SCHEMA)
    try:
        fresh = bool(_cache().exists(f"{key}:fresh:{market_data_cutoff()}"))
        running = bool(_cache().exists(f"{key}:fill"))
    except RedisError:
        return snapshot or _empty("unavailable"), False
    if snapshot is not None and fresh:
        return snapshot, False
    return (snapshot or _empty("loading")).model_copy(update={"status": "loading"}), not running


def _decode_session(
    data: bytes | None, schema: TypeAdapter[SentimentSession]
) -> SentimentSession | None:
    try:
        return schema.validate_json(decompress(data)) if data else None
    except (CompressionError, ValidationError):
        return None


def read_cached_sentiment_sessions(
    source: _Source, days: tuple[date, ...]
) -> dict[date, SentimentSession]:
    """复用已核验的限价与开盘收益，保留缺少数据的交易日。"""
    from wealth_quant.features.market_sentiment import SentimentSession

    if not days:
        return {}
    key = _key(source)
    raw = cast(list[bytes | None], _cache().mget([f"{key}:session:{day}" for day in days]))
    schema = TypeAdapter(SentimentSession)
    return {
        day: session
        for day, content in zip(days, raw, strict=True)
        if (session := _decode_session(content, schema)) is not None and session.trade_date == day
    }


def read_or_load_sentiment_session(
    source: _Source, market: EquityMarketSession
) -> SentimentSession:
    """让情绪统计和个股看板共用同一份限价核验结果。"""
    from wealth_quant.features.market_sentiment import SentimentSession
    from wealth_quant.providers.tushare.market_sentiment import market_sentiment_session

    day = market.trade_date
    key = f"{_key(source)}:session:{day}"
    schema = TypeAdapter(SentimentSession)
    cached = _decode_session(cast(bytes | None, _cache().get(key)), schema)
    if cached is not None and cached.trade_date == day:
        return cached
    with refresh_lock(key) as acquired:
        cached = _decode_session(cast(bytes | None, _cache().get(key)), schema)
        if cached is not None and cached.trade_date == day:
            return cached
        if not acquired:
            raise ValueError("个股限价正在核验，请稍后重试。")
        session = market_sentiment_session(source.provider(), market)
        _write_cache(key, compress(schema.dump_json(session)), 86_400 * 7)
        return session


def read_sentiment_warning_codes(source: _Source, session: SentimentSession) -> set[str] | None:
    """复用已核验名单，风险警示数据晚到时单独补读。"""
    from wealth_quant.providers.tushare.market_sentiment import risk_warning_codes

    if session.warning_codes is not None:
        return session.warning_codes

    def load() -> set[str]:
        codes = risk_warning_codes(source.provider(), session.trade_date)
        if codes is None:
            raise ValueError("信号日风险警示名单待核验。")
        return codes

    with suppress(ValueError):
        return cached_projection(
            "market-risk-warning-codes:v1",
            (source.key, session.trade_date),
            _WARNING_CODES,
            load,
            ttl=86_400 * 7,
        )
    return None


def refresh_market_sentiment() -> None:
    from wealth_quant.features.market_sentiment import (
        PHASE_LOOKBACK,
        market_sentiment_series,
    )
    from wealth_quant.providers.tushare import TushareProviderError

    source = _enabled_source()
    if source is None:
        return
    key = _key(source)
    end = market_data_cutoff()
    fresh_key = f"{key}:fresh:{end}"
    snapshot_key = f"{key}:snapshot"
    lock = Lock(_cache(), f"{key}:fill", timeout=150, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(fresh_key):
            return
        dates = _activity_dates(source, end)[-(_VISIBLE + PHASE_LOOKBACK) :]
        if not dates:
            raise ValueError("市场情绪缺少交易日历。")
        session_by_day = read_cached_sentiment_sessions(source, dates)
        missing = [day for day in reversed(dates) if day not in session_by_day]
        cooldown = (
            cast(list[bytes | None], _cache().mget([f"{key}:pending:{day}" for day in missing]))
            if missing
            else []
        )
        ready = [day for day, blocked in zip(missing, cooldown, strict=True) if not blocked]
        for day, session in _load_sessions(source, key, ready[:_BATCH]):
            if session is not None:
                session_by_day[day] = session
        points = market_sentiment_series(dates, session_by_day)
        visible = dates[-_VISIBLE:]
        status: MarketSentimentStatus = (
            "ok"
            if len(session_by_day) == len(dates)
            else "loading"
            if len(ready) > _BATCH
            else "incomplete"
            if points
            else "unavailable"
        )
        snapshot = MarketSentimentRead(
            status=status,
            target_date=dates[-1],
            trading_days=list(visible),
            rows=[
                MarketSentimentPointRead.model_validate(point)
                for point in points
                if point.trade_date >= visible[0]
            ],
        )
        _write_cache(snapshot_key, snapshot.model_dump_json(), 345_600)
        if status != "loading":
            _write_cache(fresh_key, "1", 86_400 if status == "ok" else 90)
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


def _load_sessions(
    source: _Source,
    key: str,
    batch: list[date],
) -> list[tuple[date, SentimentSession | None]]:
    from wealth_quant.providers.tushare import TushareProviderError

    if not batch:
        return []
    equity_namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    listings = read_market_listings(source)

    def load(day: date) -> tuple[date, SentimentSession | None]:
        try:
            provider = source.provider()
            market = read_equity_session(equity_namespace, day, provider, listings)
            session = read_or_load_sentiment_session(source, market)
        except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
            _write_cache(f"{key}:pending:{day}", "1", 120)
            return day, None
        return day, session

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(load, batch))
