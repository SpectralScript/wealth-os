"""市场趋势快照的按日对齐、数据源读取和缓存。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from redis.lock import Lock

from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff, read_equal_history
from app.infrastructure.wealth_quant.market_chart import project_market_trends
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    BENCHMARKS,
    EQUAL_WEIGHT_START,
    _cache,
    _enabled_source,
    _market_series,
    _read_cache,
    _wind_series,
    _write_cache,
    market_equal_weight,
)
from app.schemas.market_direction import (
    MarketDirectionComparisonRead,
    MarketDirectionRead,
    MarketDirectionRowRead,
    MarketReturnSpreadRead,
)
from app.schemas.market_monitor import MarketEqualWeightRead
from app.schemas.market_trend import MarketTrendParameters

if TYPE_CHECKING:
    from wealth_quant.providers.tushare.market_monitor import EqualWeightPoint

    from app.infrastructure.wealth_quant.market_breadth import EqualHistory
    from app.infrastructure.wealth_quant.market_monitor import _Source

_COMPARE_SYMBOLS = ("000985.CSI", "881001.WI")
_SECTOR_INDICES = {
    "399986.SZ": "中证银行",
    "H30184.CSI": "中证半导体",
    "930713.CSI": "中证人工智能主题",
}
_PARAMETERS = MarketTrendParameters((5, 20, 60, 10, 120, 250), (5, 20, 60), (5, 20), 0.005, 0.0002)
_SCHEMA = TypeAdapter(MarketDirectionRead)


def equal_history_points(history: EqualHistory | None) -> tuple[EqualWeightPoint, ...]:
    from wealth_quant.providers.tushare.market_monitor import chain_equal_weight

    if history is None:
        return ()
    days = history.dates
    samples = {sample.trade_date: sample for sample in history.samples}
    anchor_date = EQUAL_WEIGHT_START
    anchor_level = 1000.0
    if days and days[0] > EQUAL_WEIGHT_START:
        published = market_equal_weight()
        reference = next((row for row in published.rows if row.trade_date in samples), None)
        if reference is None:
            return ()
        anchor_date, anchor_level = reference.trade_date, reference.previous_close
    anchor = next((i for i, day in enumerate(days) if day >= anchor_date), None)
    if anchor is None:
        return ()
    start, end = anchor, anchor
    while start > 0 and days[start - 1] in samples:
        start -= 1
    while end < len(days) and days[end] in samples:
        end += 1
    if end == anchor:
        return ()
    return chain_equal_weight(
        (samples[day] for day in days[start:end]),
        anchor_date=anchor_date,
        anchor_level=anchor_level,
    )


def warm_equal_weight_rows(result: MarketEqualWeightRead) -> tuple[EqualWeightPoint, ...]:
    source = _enabled_source()
    if source is None or not result.rows:
        return ()
    history = read_equal_history(source.key)
    if not history or not history.dates or history.dates[0] >= result.start_date:
        return ()
    return tuple(
        point
        for point in equal_history_points(history)
        if point.trade_date < result.rows[0].trade_date
    )


def _context() -> tuple[_Source | None, date, EqualHistory | None, str]:
    source = _enabled_source()
    end = market_data_cutoff()
    history = read_equal_history(source.key) if source else None
    return source, end, history, f"{_SERIES_CACHE}:direction:v2:{source.key if source else 'wind'}"


def _fresh_key(key: str, end: date, history: EqualHistory | None) -> str:
    # 等权数据分批补齐时，任一实际新增交易日都会触发快照重算。
    last = history.samples[-1].trade_date if history and history.samples else None
    return f"{key}:fresh:{end}:{last}:{len(history.samples) if history else 0}"


def read_market_direction() -> tuple[MarketDirectionRead, bool]:
    _, end, history, key = _context()
    snapshot = _read_cache(key, _SCHEMA)
    try:
        fresh = bool(_cache().exists(_fresh_key(key, end, history)))
        running = bool(_cache().exists(f"{key}:fill"))
    except RedisError:
        return snapshot or MarketDirectionRead(status="unavailable", rows=[], comparisons=[]), False
    if snapshot and fresh:
        return snapshot, False
    cache = snapshot or MarketDirectionRead(status="loading", rows=[], comparisons=[])
    return cache.model_copy(update={"status": "loading"}), not running


def refresh_market_direction() -> None:
    from wealth_quant.providers.tushare import TushareProviderError

    source, end, history, key = _context()
    fresh = _fresh_key(key, end, history)
    lock = Lock(_cache(), f"{key}:fill", timeout=60, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(fresh):
            return
        snapshot, complete = _load_direction(source, end, history)
        _write_cache(key, snapshot.model_dump_json(), 345_600)
        ttl = 86_400 if complete else 240 if snapshot.status == "ok" else 45
        _write_cache(fresh, "1", ttl)
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        previous = _read_cache(key, _SCHEMA)
        snapshot = previous or MarketDirectionRead(status="unavailable", rows=[], comparisons=[])
        _write_cache(
            key, snapshot.model_copy(update={"status": "unavailable"}).model_dump_json(), 345_600
        )
        _write_cache(fresh, "1", 45)
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def _load_direction(
    source: _Source | None, end: date, history: EqualHistory | None
) -> tuple[MarketDirectionRead, bool]:
    from wealth_quant.features.market_direction import compare_market_returns
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import market_open_dates

    start = end - timedelta(days=420)
    dates: tuple[date, ...] = ()
    if source:
        calendar = TypeAdapter(tuple[date, ...])
        calendar_key = f"{_SERIES_CACHE}:calendar:{source.key}:{start}:{end}"
        dates = _read_cache(calendar_key, calendar) or ()
        if not dates:
            with suppress(TushareProviderError, TypeError, ValueError, KeyError):
                dates = market_open_dates(source.provider(), start, end)
                _write_cache(calendar_key, calendar.dump_json(dates), 86_400)
    dates = dates or (history.dates if history else ())

    symbols = {item.symbol: item.name for item in BENCHMARKS} | _SECTOR_INDICES
    with ThreadPoolExecutor(max_workers=4) as pool:
        series = list(
            pool.map(
                lambda symbol: (
                    _wind_series(start, end, source)
                    if symbol == "881001.WI"
                    else _market_series(symbol, "index", start, end, source)
                ),
                symbols,
            )
        )
    market_date = max((data.rows[-1].trade_date for data in series if data.rows), default=None)
    target_date = market_date
    if history and history.samples:
        last_equal_day = history.samples[-1].trade_date
        target_date = max(last_equal_day, market_date) if market_date else last_equal_day
    rows = []
    comparisons = []
    equal_returns = (
        {sample.trade_date: sample.return_ratio for sample in history.samples} if history else {}
    )
    for (symbol, name), data in zip(symbols.items(), series, strict=True):
        last = data.rows[-1] if data.rows else None
        closes = {bar.trade_date: bar.close for bar in data.rows}
        aligned = [closes.get(day) for day in dates if last and day <= last.trade_date]
        if last and not dates:
            aligned = list(closes.values())
        elif last and last.trade_date not in dates:
            aligned = []
        trend = project_market_trends(aligned, _PARAMETERS)[-1] if aligned else None
        rows.append(
            MarketDirectionRowRead(
                symbol=symbol,
                name=name,
                kind="index",
                segment="sector" if symbol in _SECTOR_INDICES else "benchmark",
                source=data.source,
                status="delayed"
                if last and target_date and last.trade_date < target_date
                else data.status,
                trade_date=last.trade_date if last else None,
                trend=trend,
            )
        )
        if symbol in _COMPARE_SYMBOLS:
            daily_returns = {
                bar.trade_date: bar.close / bar.previous_close - 1
                for bar in data.rows
                if bar.previous_close is not None and bar.previous_close > 0
            }
            comparison = compare_market_returns(dates, daily_returns, equal_returns)
            comparisons.append(
                MarketDirectionComparisonRead(
                    symbol=symbol,
                    name=name,
                    trade_date=comparison.trade_date,
                    windows={
                        period: MarketReturnSpreadRead.model_validate(window)
                        for period, window in comparison.windows.items()
                    },
                )
            )

    equal = equal_history_points(history)
    rows.insert(
        0,
        MarketDirectionRowRead(
            symbol="CN-A-EW",
            name="全市场等权指数",
            kind="equal-weight",
            source="WealthQuant",
            status="ok" if equal else "empty",
            trade_date=equal[-1].trade_date if equal else None,
            trend=project_market_trends([entry.close for entry in equal], _PARAMETERS)[-1]
            if equal
            else None,
        ),
    )
    snapshot = MarketDirectionRead(
        status="ok" if target_date else "unavailable",
        trade_date=target_date,
        rows=rows,
        comparisons=sorted(comparisons, key=lambda item: _COMPARE_SYMBOLS.index(item.symbol)),
    )
    complete = bool(dates) and all(
        row.status == "ok" and row.trade_date == dates[-1] for row in rows
    )
    return snapshot, complete
