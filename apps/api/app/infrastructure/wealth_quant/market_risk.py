"""市场风险的快照缓存和共享行情输入装配。"""

from __future__ import annotations

from contextlib import suppress
from dataclasses import asdict
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from redis.lock import Lock

from app.infrastructure.wealth_quant.market_activity import _activity_dates
from app.infrastructure.wealth_quant.market_breadth import (
    market_data_cutoff,
    read_market_breadth,
    refresh_market_breadth,
)
from app.infrastructure.wealth_quant.market_cache import _cache, _read_cache, _write_cache
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _enabled_source,
    _market_series,
    read_cached_equity_sessions,
)
from app.infrastructure.wealth_quant.market_sentiment import (
    read_cached_sentiment_sessions,
    read_market_sentiment,
    refresh_market_sentiment,
)
from app.schemas.market_risk import MarketRiskPointRead, MarketRiskRead, MarketRiskRulesRead

if TYPE_CHECKING:
    from app.infrastructure.wealth_quant.market_monitor import _Source

_VISIBLE = 30
_BENCHMARK = "000985.CSI"
_SCHEMA = TypeAdapter(MarketRiskRead)
_CACHE_PREFIX = f"{_SERIES_CACHE}:risk:v3"


def read_market_risk() -> tuple[MarketRiskRead, bool]:
    source = _enabled_source()
    if source is None:
        return MarketRiskRead(status="unconfigured", rows=[]), False
    return read_market_risk_for_source(source, market_data_cutoff())


def read_market_risk_for_source(source: _Source, end: date) -> tuple[MarketRiskRead, bool]:
    """按与市场环境一致的来源和收盘批次读取风险证据。"""
    key = f"{_CACHE_PREFIX}:{source.key}"
    snapshot = _read_cache(key, _SCHEMA)
    try:
        current = _cache().exists(f"{key}:fresh:{end}")
        running = _cache().exists(f"{key}:fill")
        if snapshot is None:
            for version in (2, 1):
                legacy_key = f"{_SERIES_CACHE}:risk:v{version}:{source.key}"
                legacy = _read_cache(legacy_key, _SCHEMA)
                if legacy is not None:
                    if _cache().exists(f"{legacy_key}:fresh:{end}"):
                        return legacy, not running
                    snapshot = snapshot or legacy
    except RedisError:
        fallback = snapshot or MarketRiskRead(status="unavailable", rows=[])
        return fallback.model_copy(update={"status": "unavailable", "target_date": None}), False
    if current and snapshot is not None:
        return snapshot, False
    fallback = snapshot or MarketRiskRead(status="loading", rows=[])
    return fallback.model_copy(update={"status": "loading", "target_date": None}), not running


def refresh_market_risk() -> None:
    from wealth_quant.providers.tushare import TushareProviderError

    source = _enabled_source()
    if source is None:
        return
    end = market_data_cutoff()
    key = f"{_CACHE_PREFIX}:{source.key}"
    fresh_key = f"{key}:fresh:{end}"
    lock = Lock(_cache(), f"{key}:fill", timeout=120, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(fresh_key):
            return
        snapshot, needs_equity, needs_sentiment = _load_snapshot(source, end)
        _write_cache(key, snapshot.model_dump_json(), 345_600)
        _write_cache(fresh_key, "1", 86_400 if snapshot.status == "ok" else 30)
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        old = _read_cache(key, _SCHEMA)
        fallback = (old or MarketRiskRead(status="unavailable", rows=[])).model_copy(
            update={"status": "unavailable", "target_date": None}
        )
        _write_cache(key, fallback.model_dump_json(), 345_600)
        _write_cache(fresh_key, "1", 60)
        return
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()

    # 仅在共享数据缺失时触发已有补齐流程，两者各自持有写锁和退避状态。
    if needs_equity and read_market_breadth()[1]:
        refresh_market_breadth()
    if needs_sentiment and read_market_sentiment()[1]:
        refresh_market_sentiment()


def _load_snapshot(source: _Source, end: date) -> tuple[MarketRiskRead, bool, bool]:
    from wealth_quant.features.market_risk import (
        DEFAULT_RISK_THRESHOLDS,
        EXTREME_RETURN_CUTOFF,
        GAP_DOWN_CUTOFF,
        WINDOW,
        market_risk_series,
    )

    days = _activity_dates(source, end)
    if not days:
        raise ValueError("市场风险缺少交易日历。")
    stock_days = days[-(_VISIBLE + WINDOW - 1) :]
    visible_days = days[-_VISIBLE:]
    equity = read_cached_equity_sessions(source, stock_days)
    sentiment = read_cached_sentiment_sessions(source, visible_days)
    benchmark = _market_series(_BENCHMARK, "index", end - timedelta(days=420), end, source)
    bars = {bar.trade_date: bar for bar in benchmark.rows}
    points = market_risk_series(
        days,
        closes={day: bar.close for day, bar in bars.items()},
        highs={day: bar.high for day, bar in bars.items()},
        lows={day: bar.low for day, bar in bars.items()},
        sessions=equity,
        sentiment=sentiment,
        visible=_VISIBLE,
    )
    needs_equity = len(equity) != len(stock_days)
    needs_sentiment = len(sentiment) != len(visible_days)
    has_data = bool(benchmark.rows or equity or sentiment)
    complete = (
        days[-1] in bars
        and all(day in bars for day in visible_days)
        and not needs_equity
        and not needs_sentiment
    )
    return (
        MarketRiskRead(
            status="ok" if complete else "incomplete" if has_data else "loading",
            target_date=days[-1],
            rules=MarketRiskRulesRead(
                **asdict(DEFAULT_RISK_THRESHOLDS),
                extreme_return_cutoff=EXTREME_RETURN_CUTOFF,
                gap_down_cutoff=GAP_DOWN_CUTOFF,
            ),
            rows=[
                MarketRiskPointRead.model_validate(point)
                for point in points
                if point.trade_date in bars
                or point.trade_date in equity
                or point.trade_date in sentiment
            ],
        ),
        needs_equity,
        needs_sentiment,
    )
