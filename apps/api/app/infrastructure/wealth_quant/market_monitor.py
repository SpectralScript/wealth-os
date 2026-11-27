"""平台行情投影。凭据和展示缓存归 WealthOS，来源读取及等权计算归 WealthQuant。"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING, Literal, cast
from zlib import compress, decompress
from zlib import error as CompressionError

from pydantic import TypeAdapter, ValidationError
from redis import Redis
from redis.exceptions import RedisError
from redis.lock import Lock
from sqlalchemy import select

from app.application.source_credentials import CredentialResolutionError, SourceCredentialRef
from app.core.config import get_settings
from app.core.time import now_china
from app.db.session import SessionLocal
from app.infrastructure.source_control_composition import build_source_credential_resolver
from app.infrastructure.wealth_quant.market_chart import (
    market_chart_warmup_days,
    project_market_trends,
    project_price_analytics,
)
from app.models.source_control import SourceControlConnection
from app.schemas.instrument_market_details import InstrumentMarketDetailRead, MarketDetailSection
from app.schemas.market_monitor import (
    EqualWeightPointRead,
    MarketBenchmarkRead,
    MarketEqualWeightRead,
    MarketKind,
    MarketMonitorBar,
    MarketMonitorRead,
    MarketMonitorSeries,
)
from app.schemas.market_trend import MarketTrendParameters

if TYPE_CHECKING:
    from wealth_quant.providers.tushare import TushareProvider
    from wealth_quant.providers.tushare.market_monitor import EquityListing, EquityMarketSession


@dataclass(frozen=True, slots=True)
class Benchmark:
    symbol: str
    name: str
    group: Literal["market", "size", "style"]
    focus: str


BENCHMARKS = (
    Benchmark("000001.SH", "上证指数", "market", "沪市整体趋势"),
    Benchmark("399001.SZ", "深证成指", "market", "深市代表性股票"),
    Benchmark("881001.WI", "万得全 A", "market", "A 股整体趋势"),
    Benchmark("000985.CSI", "中证全指", "market", "沪深北宽基基准"),
    Benchmark("000300.SH", "沪深 300", "size", "大盘核心资产"),
    Benchmark("000905.SH", "中证 500", "size", "中盘股"),
    Benchmark("000510.SH", "中证 A500", "size", "各行业代表性龙头"),
    Benchmark("000852.SH", "中证 1000", "size", "中小盘股"),
    Benchmark("932000.CSI", "中证 2000", "size", "小微盘风格"),
    Benchmark("000922.CSI", "中证红利", "style", "高股息风格"),
    Benchmark("399006.SZ", "创业板指", "style", "创业板成长风格"),
    Benchmark("000688.SH", "科创 50", "style", "科创板代表性大盘股"),
    Benchmark("000680.SH", "科创综指", "style", "科创板整体表现"),
)
EQUAL_WEIGHT_START = date(2026, 11, 1)
_FRESH_SECONDS = 240
_HISTORY_SECONDS = 86_400 * 400
_SERIES_CACHE = "wealth-os:market-monitor:v1"


@dataclass(frozen=True, slots=True)
class _Source:
    key: str
    token: str = field(repr=False)
    timeout: float

    def resolve(self) -> str:
        return self.token

    def provider(self) -> TushareProvider:
        from wealth_quant.providers.tushare import TushareConfig

        return TushareConfig(
            timeout_seconds=self.timeout,
            maximum_attempts=1,
        ).create_provider(token_provider=self, official_https=True)


def _enabled_source() -> _Source | None:
    settings = get_settings()
    with SessionLocal() as session:
        record = session.scalar(
            select(SourceControlConnection).filter_by(
                connector_code="tushare", environment=settings.environment, enabled=True
            )
        )
        if record is None or record.quota_policy or record.compliance_policy:
            return None
        try:
            token = (
                build_source_credential_resolver(settings)
                .resolve(SourceCredentialRef(record.credential_ref))
                .require("access_token")
            )
        except (CredentialResolutionError, ValueError):
            return None
        return _Source(
            f"{record.id}:{record.lock_version}",
            token,
            min(float(cast(float | str, record.config.get("timeout_seconds", 5))), 5),
        )


@lru_cache(maxsize=1)
def _cache() -> Redis:
    return Redis.from_url(get_settings().redis_url, socket_connect_timeout=1, socket_timeout=2)


def _read_cache[T](key: str, schema: TypeAdapter[T]) -> T | None:
    try:
        content = cast(bytes | None, _cache().get(key))
        return schema.validate_json(content) if content else None
    except (RedisError, ValidationError):
        return None


def _write_cache(key: str, content: str | bytes, seconds: int) -> None:
    try:
        _cache().set(key, content, ex=seconds)
    except RedisError:
        pass


def _market_series(
    symbol: str,
    kind: MarketKind,
    start: date,
    end: date,
    source: _Source | None,
) -> MarketMonitorSeries:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import market_daily_bars

    result = MarketMonitorSeries(
        symbol=symbol, kind=kind, source="TuShare", status="unconfigured", rows=[]
    )
    if source is None:
        return result
    key = f"{_SERIES_CACHE}:bars:{source.key}:{kind}:{symbol}:{start}:{end}"
    adapter = TypeAdapter(MarketMonitorSeries)
    cached = _read_cache(key, adapter)
    if cached is not None:
        return cached
    try:
        bars = market_daily_bars(source.provider(), kind, symbol, start, end)
        result.rows = [MarketMonitorBar.model_validate(bar) for bar in bars]
        result.status = "ok" if bars else "empty"
        _write_cache(key, result.model_dump_json(), _FRESH_SECONDS)
        if bars:
            _write_cache(f"{key}:last-good", result.model_dump_json(), 86_400)
    except (TushareProviderError, TypeError, ValueError, KeyError):
        fallback = _read_cache(f"{key}:last-good", adapter)
        if fallback is not None:
            result = fallback
        result.status = "delayed" if result.rows else "unavailable"
    return result


def market_series(
    symbol: str, kind: MarketKind, days: int, *, trend: MarketTrendParameters | None = None
) -> MarketMonitorSeries:
    today = now_china().date()
    visible_start = today - timedelta(days=days - 1)
    start = visible_start - timedelta(days=max(152, market_chart_warmup_days(trend)) if trend else 0)
    source = _enabled_source()
    if symbol == "881001.WI" and kind == "index":
        result = _wind_series(start, today, source)
    else:
        result = _market_series(symbol, kind, start, today, source)
    if not trend:
        return result
    closes = [bar.close for bar in result.rows]
    trends = project_market_trends(closes, trend)
    visible_rows = [
        bar.model_copy(update={"trend": indicators})
        for bar, indicators in zip(result.rows, trends, strict=True)
        if bar.trade_date >= visible_start
    ]
    status = "empty" if not visible_rows and result.status == "ok" else result.status
    return result.model_copy(
        update={
            "rows": visible_rows,
            "status": status,
            "analytics": project_price_analytics(closes) if visible_rows else None,
        }
    )


def market_instrument_detail(
    symbol: str, kind: MarketKind, section: MarketDetailSection
) -> InstrumentMarketDetailRead:
    from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError
    from wealth_quant.providers.tushare.instrument_details import instrument_details
    from wealth_quant.providers.wind_index import WIND_ALL_A, wind_all_a_profile

    source = _enabled_source()
    as_of = now_china().date()
    wind = kind == "index" and symbol == WIND_ALL_A
    if wind and section != "profile":
        return InstrumentMarketDetailRead(source="Wind", status="unsupported")
    if source is None and not wind:
        return InstrumentMarketDetailRead(status="unconfigured")
    scope = source.key if source else "wind"
    key = f"{_SERIES_CACHE}:detail:{scope}:{kind}:{symbol}:{section}:{as_of}"
    cached = _read_cache(key, TypeAdapter(InstrumentMarketDetailRead))
    if cached is not None:
        return cached

    block = None
    result = InstrumentMarketDetailRead(status="empty")
    if source is not None:
        try:
            block = instrument_details(source.provider(), kind, symbol, section, as_of)
        except TushareProviderError as error:
            result.status = (
                "permission" if error.kind == TushareErrorKind.PERMISSION else "unavailable"
            )
        except (TypeError, ValueError, KeyError):
            result.status = "unavailable"
    if wind and (block is None or not block.fields):
        try:
            block = wind_all_a_profile()
        except (OSError, TypeError, ValueError, KeyError):
            result = InstrumentMarketDetailRead(source="Wind", status="unavailable")
    if block and (block.fields or block.constituents or block.nav_history):
        result = InstrumentMarketDetailRead.model_validate({**asdict(block), "status": "ok"})
    _write_cache(key, result.model_dump_json(), 900 if result.status == "ok" else 30)
    return result


def _wind_series(start: date, end: date, source: _Source | None) -> MarketMonitorSeries:
    from wealth_quant.providers.wind_index import wind_all_a_daily_bars

    result = _market_series("881001.WI", "index", start, end, source)
    if result.rows:
        return result
    start = max(start, end - timedelta(days=365))
    key = f"{_SERIES_CACHE}:bars:wind:881001.WI:{start}:{end}"
    schema = TypeAdapter(MarketMonitorSeries)
    cached = _read_cache(key, schema)
    if cached is not None:
        return cached
    result.source = "Wind"
    try:
        bars = wind_all_a_daily_bars(start, end)
        result.rows = [MarketMonitorBar.model_validate(bar) for bar in bars]
        result.status = "ok" if bars else "empty"
        _write_cache(key, result.model_dump_json(), _FRESH_SECONDS)
        if bars:
            _write_cache(f"{key}:last-good", result.model_dump_json(), 86_400)
    except (OSError, TypeError, ValueError, KeyError, AttributeError):
        result = _read_cache(f"{key}:last-good", schema) or result
        result.status = "delayed" if result.rows else "unavailable"
    return result


def market_overview() -> MarketMonitorRead:
    today = now_china().date()
    source = _enabled_source()
    key = f"{_SERIES_CACHE}:overview-board:{source.key if source else 'unconfigured'}"
    schema = TypeAdapter(MarketMonitorRead)
    cached = _read_cache(key, schema)
    if cached is not None:
        return cached
    lock = Lock(_cache(), f"{key}:refresh", timeout=40, blocking_timeout=14)
    acquired = False
    with suppress(RedisError):
        acquired = lock.acquire()
    try:
        cached = _read_cache(key, schema)
        if cached is not None:
            return cached
        result = _load_market_overview(today, source)
        complete = all(item.status == "ok" for item in result.items)
        _write_cache(key, result.model_dump_json(), _FRESH_SECONDS if complete else 20)
        return result
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def _load_market_overview(today: date, source: _Source | None) -> MarketMonitorRead:
    start = today - timedelta(days=29)

    def load_benchmark(benchmark: Benchmark) -> MarketBenchmarkRead:
        series = (
            _wind_series(start, today, source)
            if benchmark.symbol == "881001.WI"
            else _market_series(benchmark.symbol, "index", start, today, source)
        )
        last = series.rows[-1] if series.rows else None
        return MarketBenchmarkRead(
            symbol=benchmark.symbol,
            name=benchmark.name,
            group=benchmark.group,
            focus=benchmark.focus,
            source=series.source,
            status=series.status,
            trade_date=last.trade_date if last else None,
            close=last.close if last else None,
            previous_close=last.previous_close if last else None,
            recent_closes=[bar.close for bar in series.rows[-14:]],
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        items = list(pool.map(load_benchmark, BENCHMARKS))
    resolved_dates = [entry.trade_date for entry in items if entry.trade_date]
    market_date = max(resolved_dates, default=None)
    for entry in items:
        if entry.status == "ok" and entry.trade_date != market_date:
            entry.status = "delayed"
    return MarketMonitorRead(trade_date=market_date, checked_at=now_china(), items=items)


def equity_session_key(namespace: str, day: date) -> str:
    return f"{namespace}:verified:v1:{day}"


@lru_cache(maxsize=1)
def equity_session_schema() -> TypeAdapter[EquityMarketSession]:
    from wealth_quant.providers.tushare.market_monitor import EquityMarketSession

    return TypeAdapter(EquityMarketSession)


def decode_equity_session(content: bytes | None) -> EquityMarketSession | None:
    try:
        return equity_session_schema().validate_json(decompress(content)) if content else None
    except (CompressionError, ValidationError):
        return None


def read_cached_equity_sessions(
    source: _Source, days: tuple[date, ...]
) -> dict[date, EquityMarketSession]:
    """读取行情监测共享的已核验全市场交易日输入。"""
    if not days:
        return {}
    namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    keys = [equity_session_key(namespace, day) for day in days]
    raw = cast(list[bytes | None], _cache().mget(keys))
    return {
        day: session
        for day, content in zip(days, raw, strict=True)
        if (session := decode_equity_session(content)) is not None and session.trade_date == day
    }


def read_equity_session(
    namespace: str,
    day: date,
    provider: TushareProvider,
    listings: tuple[EquityListing, ...],
    *,
    require_amounts: bool = False,
) -> EquityMarketSession:
    from wealth_quant.providers.tushare.market_monitor import (
        enrich_equity_market_amounts,
        market_equity_session,
    )

    key = equity_session_key(namespace, day)
    lock = Lock(_cache(), f"{key}:fill", timeout=30, blocking_timeout=12)
    acquired = False
    try:
        cached = decode_equity_session(cast(bytes | None, _cache().get(key)))
        if cached is not None and (not require_amounts or cached.amounts_cny is not None):
            return cached
        acquired = lock.acquire()
        if not acquired:
            raise ValueError("全市场行情正在核验。")
        cached = decode_equity_session(cast(bytes | None, _cache().get(key)))
        if cached is not None:
            if not require_amounts or cached.amounts_cny is not None:
                return cached
            sample = enrich_equity_market_amounts(provider, cached, listings)
        else:
            sample = market_equity_session(provider, day, listings)
        _write_cache(key, compress(equity_session_schema().dump_json(sample)), _HISTORY_SECONDS)
        return sample
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def market_equal_weight() -> MarketEqualWeightRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import (
        EqualWeightSample,
        EquityListing,
        chain_equal_weight,
        market_equity_listings,
        market_open_dates,
    )

    result = MarketEqualWeightRead(
        start_date=EQUAL_WEIGHT_START, status="incomplete", pending_date=None, rows=[]
    )
    source = _enabled_source()
    if source is None:
        result.status = "unconfigured"
        return result
    today = now_china().date()
    if today < EQUAL_WEIGHT_START:
        return result
    namespace = f"{_SERIES_CACHE}:equal:{source.key}"
    provider = source.provider()
    session_dates = TypeAdapter(tuple[date, ...])
    listing_schema = TypeAdapter(tuple[EquityListing, ...])
    sample_schema = TypeAdapter(EqualWeightSample)
    samples = []
    lock = Lock(_cache(), f"{namespace}:fill", timeout=90, blocking_timeout=0)
    try:
        days = _read_cache(f"{namespace}:calendar:{today}", session_dates)
        if days is None:
            days = market_open_dates(provider, EQUAL_WEIGHT_START, today)
            _write_cache(f"{namespace}:calendar:{today}", session_dates.dump_json(days), 86_400)
        if not days:
            return result
        listing = None
        loaded = 0
        for day in days:
            result.pending_date = day
            key = f"{namespace}:sample:{day}"
            sample = _read_cache(key, sample_schema)
            if sample is None:
                if loaded == 8 or (not lock.owned() and not lock.acquire()):
                    result.status = "loading"
                    break
                if _read_cache(f"{key}:pending", TypeAdapter(bool)):
                    break
                if listing is None:
                    listing = _read_cache(f"{namespace}:listings:{today}", listing_schema)
                    if listing is None:
                        listing = market_equity_listings(provider)
                        _write_cache(
                            f"{namespace}:listings:{today}",
                            listing_schema.dump_json(listing),
                            86_400,
                        )
                try:
                    sample = read_equity_session(namespace, day, provider, listing).equal_weight()
                except (TushareProviderError, TypeError, ValueError, KeyError):
                    _write_cache(f"{key}:pending", "true", 75)
                    break
                _write_cache(key, sample_schema.dump_json(sample), _HISTORY_SECONDS)
                loaded += 1
            samples.append(sample)
        else:
            result.status = "ok"
            result.pending_date = None
    except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
        pass
    finally:
        try:
            if lock.owned():
                lock.release()
        except RedisError:
            pass
    result.rows = [
        EqualWeightPointRead.model_validate(point) for point in chain_equal_weight(samples)
    ]
    return result
