"""市场广度的缓存、并发控制和历史分批读取。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter
from redis.exceptions import RedisError
from redis.lock import Lock

from app.core.time import now_china
from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_cache import (
    _cache,
    _read_cache,
    _write_cache,
    cached_projection,
)
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    _market_series,
    decode_equity_session,
    equity_session_key,
    read_equity_session,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.source import digest
from app.schemas.market_breadth import (
    BreadthBenchmarkPointRead,
    BreadthBenchmarkSymbol,
    MarketBreadthHistoryRead,
    MarketBreadthPointRead,
    MarketBreadthRead,
    MarketBreadthStatus,
)

if TYPE_CHECKING:
    from wealth_quant.providers.tushare.market_monitor import EqualWeightSample, EquityMarketSession

    from app.infrastructure.managed_tushare import ManagedTushareSource as _Source

_VISIBLE_SESSIONS = 20
_CHART_SESSIONS = 60
_STORED_SESSIONS = _CHART_SESSIONS + 1
EQUITY_HISTORY_SESSIONS = 250
_BATCH_SIZE = 16
_FAILURE_TTL = 120
_SCHEMA = TypeAdapter(MarketBreadthRead)


def market_data_cutoff() -> date:
    now = now_china()
    return now.date() if now.hour >= 17 else now.date() - timedelta(days=1)


def _namespace(source_key: str) -> str:
    return f"{_SERIES_CACHE}:breadth:v2:{source_key}"


@dataclass(frozen=True, slots=True)
class EqualHistory:
    dates: tuple[date, ...]
    samples: tuple[EqualWeightSample, ...]


def _equal_history_schema() -> TypeAdapter[EqualHistory]:
    from wealth_quant.providers.tushare.market_monitor import EqualWeightSample

    adapter = TypeAdapter(EqualHistory)
    adapter.rebuild(_types_namespace={"EqualWeightSample": EqualWeightSample})
    return adapter


def read_equal_history(source_key: str) -> EqualHistory | None:
    schema = _equal_history_schema()
    return _read_cache(f"{_namespace(source_key)}:equal-history", schema) or _read_cache(
        f"{_SERIES_CACHE}:breadth:v1:{source_key}:equal-history", schema
    )


def read_market_breadth() -> tuple[MarketBreadthRead, bool]:
    """只返回已计算快照，首次补历史与页面请求隔离。"""
    snapshot, refresh = _read_snapshot(_enabled_source())
    dates = snapshot.trading_days[-_VISIBLE_SESSIONS:]
    rows = (
        [row for row in snapshot.rows if row.trade_date >= dates[0]]
        if dates
        else (snapshot.rows[-_VISIBLE_SESSIONS:])
    )
    return snapshot.model_copy(update={"rows": rows, "trading_days": dates}), refresh


def _read_snapshot(source: _Source | None) -> tuple[MarketBreadthRead, bool]:
    if source is None:
        return MarketBreadthRead(status="unconfigured", rows=[]), False
    namespace = _namespace(source.key)
    latest = _read_cache(f"{namespace}:snapshot:{_STORED_SESSIONS}", _SCHEMA)
    legacy = f"{_SERIES_CACHE}:breadth:v1:{source.key}:snapshot"
    latest = (
        latest
        or _read_cache(f"{legacy}:{_STORED_SESSIONS}", _SCHEMA)
        or _read_cache(legacy, _SCHEMA)
    )
    try:
        waiting = bool(
            _cache().exists(
                f"{namespace}:retry:{market_data_cutoff()}:{EQUITY_HISTORY_SESSIONS}:{_STORED_SESSIONS}"
            )
        )
        running = bool(_cache().exists(f"{namespace}:fill"))
    except RedisError:
        return MarketBreadthRead(status="unavailable", rows=[]), False
    if waiting and latest:
        return latest, False
    snapshot = latest or MarketBreadthRead(status="loading", rows=[])
    return snapshot.model_copy(update={"status": "loading"}), not running and not waiting


def read_market_breadth_history(
    symbol: BreadthBenchmarkSymbol,
) -> tuple[MarketBreadthHistoryRead, bool]:
    from wealth_quant.features import market_breadth as analytics

    source = _enabled_source()
    snapshot, refresh = _read_snapshot(source)
    visible = snapshot.trading_days[-_CHART_SESSIONS:]
    result = MarketBreadthHistoryRead(
        status=snapshot.status,
        target_date=snapshot.target_date,
        trading_days=visible,
        rows=[row for row in snapshot.rows if visible and row.trade_date >= visible[0]],
        benchmark_symbol=symbol,
        benchmark=[],
    )
    if not visible or not source:
        return result, refresh
    # 与市场趋势共用同一个日线缓存范围，基准缺口不阻止市场广度独立展示。
    end = market_data_cutoff()
    series = _market_series(symbol, "index", end - timedelta(days=420), end, source)
    history = read_equal_history(source.key)
    calendar = sorted(set(snapshot.trading_days).union(history.dates if history else ()))
    context_dates = [day for day in calendar if day <= visible[-1]]
    close = {bar.trade_date: bar.close for bar in series.rows}
    extremes = {
        row.trade_date: {
            window: (value.high_count, value.low_count) for window, value in row.extremes.items()
        }
        for row in snapshot.rows
    }

    def project() -> list[BreadthBenchmarkPointRead]:
        return [
            BreadthBenchmarkPointRead.model_validate(point)
            for point in analytics.compare_breadth_with_benchmark(context_dates, close, extremes)
            if point.trade_date >= visible[0]
        ]

    result.benchmark = cached_projection(
        "breadth-benchmark:v1",
        (
            digest(Path(analytics.__file__)) if analytics.__file__ else "",
            context_dates,
            sorted(close.items()),
            [(day, sorted(values.items())) for day, values in sorted(extremes.items())],
            visible[0],
        ),
        TypeAdapter(list[BreadthBenchmarkPointRead]),
        project,
    )
    return result, refresh


def refresh_market_breadth() -> None:
    from wealth_quant.features.market_breadth import HISTORY_SESSIONS, market_breadth_series
    from wealth_quant.providers.tushare import TushareProviderError

    source = _enabled_source()
    if source is None:
        return
    namespace = _namespace(source.key)
    equity_namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    end = market_data_cutoff()
    retry_key = f"{namespace}:retry:{end}:{EQUITY_HISTORY_SESSIONS}:{_STORED_SESSIONS}"
    snapshot_key = f"{namespace}:snapshot:{_STORED_SESSIONS}"
    lock = Lock(_cache(), f"{namespace}:fill", timeout=150, blocking_timeout=0)
    acquired = False
    try:
        acquired = lock.acquire()
        if not acquired or _cache().exists(retry_key):
            return
        dates = read_market_calendar(source, end - timedelta(days=420), end)[
            -EQUITY_HISTORY_SESSIONS:
        ]
        if len(dates) < EQUITY_HISTORY_SESSIONS:
            raise ValueError("交易日历缺少市场广度所需历史。")
        keys = [equity_session_key(equity_namespace, day) for day in dates]
        contents = cast(list[bytes | None], _cache().mget(keys))
        sessions: dict[date, EquityMarketSession] = {}
        for day, content in zip(dates, contents, strict=True):
            session = decode_equity_session(content)
            if session and session.trade_date == day:
                sessions[day] = session
        missing = [day for day in reversed(dates) if day not in sessions]
        pending_keys = [f"{namespace}:pending:{day}" for day in missing]
        failures = cast(list[bytes | None], _cache().mget(pending_keys)) if pending_keys else []
        batch = [day for day, failed in zip(missing, failures, strict=True) if not failed][
            :_BATCH_SIZE
        ]
        listings = read_market_listings(source) if batch else None
        if listings is not None:

            def load(day: date) -> EquityMarketSession | None:
                try:
                    return read_equity_session(equity_namespace, day, source.provider(), listings)
                except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
                    _write_cache(f"{namespace}:pending:{day}", "1", _FAILURE_TTL)
                    return None

            with ThreadPoolExecutor(max_workers=4) as pool:
                for day, sample in zip(batch, pool.map(load, batch), strict=True):
                    if sample is not None:
                        sessions[day] = sample
        status: MarketBreadthStatus = (
            "ok"
            if len(sessions) == len(dates)
            else (
                "loading"
                if len(missing) - len(batch) > sum(bool(value) for value in failures)
                else "incomplete"
            )
        )
        if not sessions and status == "incomplete":
            status = "unavailable"
        latest = sessions.get(dates[-1])
        if latest is not None and latest.volumes_shares is None:
            with suppress(TushareProviderError, RedisError, TypeError, ValueError, KeyError):
                sessions[dates[-1]] = read_equity_session(
                    equity_namespace,
                    dates[-1],
                    source.provider(),
                    listings if listings is not None else read_market_listings(source),
                    require_volumes=True,
                )
        if sessions:
            samples = tuple(sessions[day].equal_weight() for day in dates if day in sessions)
            _write_cache(
                f"{namespace}:equal-history",
                _equal_history_schema().dump_json(EqualHistory(dates, samples)),
                345_600,
            )
        breadth_dates = dates[-(HISTORY_SESSIONS + _STORED_SESSIONS) :]
        rows = market_breadth_series(
            breadth_dates, {day: sessions[day] for day in breadth_dates if day in sessions}
        )
        snapshot = MarketBreadthRead(
            status=status,
            target_date=dates[-1],
            available_sessions=len(sessions),
            requested_sessions=len(dates),
            trading_days=list(dates[-_STORED_SESSIONS:]),
            rows=[
                MarketBreadthPointRead.model_validate(point)
                for point in rows
                if point.trade_date >= dates[-_STORED_SESSIONS]
            ],
        )
        _write_cache(snapshot_key, snapshot.model_dump_json(), 345_600)
        if status != "loading":
            _write_cache(retry_key, "1", 86_400 if status == "ok" else 60)
    except (TushareProviderError, RedisError, TypeError, ValueError, KeyError):
        previous = _read_cache(snapshot_key, _SCHEMA) or _read_cache(
            f"{namespace}:snapshot", _SCHEMA
        )
        fallback = (
            previous.model_copy(update={"status": "incomplete"})
            if previous
            else (MarketBreadthRead(status="unavailable", rows=[]))
        )
        _write_cache(snapshot_key, fallback.model_dump_json(), 345_600)
        _write_cache(retry_key, "1", 60)
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()
