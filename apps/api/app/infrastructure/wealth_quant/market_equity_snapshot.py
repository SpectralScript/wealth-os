"""按交易日缓存全市场日线与每日指标，按请求选择成分。"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, FiniteFloat, TypeAdapter
from redis.exceptions import RedisError

from app.core.time import now_china
from app.infrastructure.managed_tushare import ManagedTushareSource as _Source
from app.infrastructure.managed_tushare import enabled_tushare_source as _enabled_source
from app.infrastructure.wealth_quant.market_breadth import market_data_cutoff
from app.infrastructure.wealth_quant.market_cache import _read_cache, _write_cache, refresh_lock
from app.infrastructure.wealth_quant.market_monitor import read_market_calendar
from app.schemas.market_equity_snapshot import (
    EquitySnapshotStatus,
    MarketEquitySnapshotRead,
    MarketEquitySnapshotRequest,
    MarketEquitySnapshotRow,
)

if TYPE_CHECKING:
    from wealth_quant.providers.tushare import TushareProvider


class _DailyDataset(BaseModel):
    status: EquitySnapshotStatus
    rows: dict[str, dict[str, FiniteFloat]] = Field(default_factory=dict)


_SCHEMA = TypeAdapter(_DailyDataset)


def _read_dataset(
    source: _Source,
    day: date,
    name: str,
    fetch: Callable[[TushareProvider, date], dict[str, dict[str, float]]],
) -> _DailyDataset:
    from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError

    key = f"wealth-os:equity-snapshot:v1:{source.key}:{day}:{name}"
    existing = _read_cache(key, _SCHEMA)
    if existing is not None:
        return existing
    with refresh_lock(key) as acquired:
        existing = _read_cache(key, _SCHEMA)
        if existing is not None:
            return existing
        if not acquired:
            return _DailyDataset(status="unavailable")
        try:
            rows = fetch(source.provider(), day)
            result = _DailyDataset(status="ok" if rows else "empty", rows=rows)
        except TushareProviderError as exc:
            result = _DailyDataset(
                status="permission" if exc.kind == TushareErrorKind.PERMISSION else "unavailable"
            )
        except (RedisError, KeyError, TypeError, ValueError):
            result = _DailyDataset(status="unavailable")
        ttl = 45
        if result.status == "ok":
            ttl = 60 if day >= now_china().date() else 86_400
        _write_cache(key, _SCHEMA.dump_json(result), ttl)
        return result


def read_equity_snapshot(request: MarketEquitySnapshotRequest) -> MarketEquitySnapshotRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.instrument_details import (
        stock_session_indicators,
        stock_session_quotes,
    )

    quotes = request.include != "indicators"
    indicators = request.include != "quotes"
    day = request.trade_date

    def without_rows(status: EquitySnapshotStatus) -> MarketEquitySnapshotRead:
        return MarketEquitySnapshotRead(
            trade_date=day,
            quotes_status=status if quotes else None,
            indicators_status=status if indicators else None,
        )

    source = _enabled_source()
    if source is None:
        return without_rows("unconfigured")
    cutoff = market_data_cutoff()
    if day is not None and day > cutoff:
        return without_rows("empty")
    if day is None:
        try:
            calendar = read_market_calendar(source, cutoff - timedelta(days=20), cutoff)
        except (TushareProviderError, RedisError, KeyError, TypeError, ValueError):
            return without_rows("unavailable")
        day = calendar[-1] if calendar else None
        if day is None:
            return without_rows("empty")

    if quotes and indicators:
        with ThreadPoolExecutor(max_workers=2) as pool:
            daily_read = pool.submit(_read_dataset, source, day, "daily", stock_session_quotes)
            basic = _read_dataset(source, day, "daily-basic", stock_session_indicators)
            daily = daily_read.result()
    elif quotes:
        daily, basic = _read_dataset(source, day, "daily", stock_session_quotes), None
    else:
        daily, basic = None, _read_dataset(source, day, "daily-basic", stock_session_indicators)

    prices = daily.rows if daily else {}
    metrics = basic.rows if basic else {}
    return MarketEquitySnapshotRead(
        trade_date=day,
        quotes_status=daily.status if daily else None,
        indicators_status=basic.status if basic else None,
        items={
            symbol: MarketEquitySnapshotRow.model_validate(
                prices.get(symbol, {}) | metrics.get(symbol, {})
            )
            for symbol in dict.fromkeys(request.symbols)
            if symbol in prices or symbol in metrics
        },
    )
