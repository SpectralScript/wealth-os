"""平台行情投影。凭据和展示缓存归 WealthOS，来源读取及等权计算归 WealthQuant。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast
from zlib import compress, decompress
from zlib import error as CompressionError

from pydantic import TypeAdapter, ValidationError
from redis.exceptions import RedisError
from redis.lock import Lock
from wealth_quant.features.chart_bars import (
    ChartBar,
    ChartBarPeriod,
    aggregate_chart_bars,
    chart_period_start,
)

from app.core.time import now_china
from app.domain.financial_objects import FinancialMembershipRead
from app.infrastructure.managed_data import standard_data_admission
from app.infrastructure.managed_tushare import (
    ManagedTushareSource as _Source,
)
from app.infrastructure.managed_tushare import (
    enabled_tushare_source as _enabled_source,
)
from app.infrastructure.wealth_quant.market_cache import (
    _cache,
    _read_cache,
    _write_cache,
    cached_projection,
    read_cache_batch,
    refresh_lock,
)
from app.infrastructure.wealth_quant.market_chart import (
    CHART_HISTORY_FIRST,
    chart_history_start,
    chart_warmup_start,
    market_chart_warmup_days,
    project_market_trends,
    project_price_analytics,
)
from app.infrastructure.wealth_quant.market_chart_adjustment import project_adjusted_market_series
from app.infrastructure.wealth_quant.market_series_cache import read_daily_series
from app.infrastructure.wealth_quant.source import digest
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.instrument_market_details import InstrumentMarketDetailRead, MarketDetailSection
from app.schemas.market_monitor import (
    EqualWeightPointRead,
    MarketBenchmarkRead,
    MarketEqualWeightRead,
    MarketHistoryPageRead,
    MarketKind,
    MarketMonitorBar,
    MarketMonitorRead,
    MarketMonitorSeries,
    MarketObservationRead,
    MarketPriceAdjustment,
    MarketPriceObservationRead,
    MarketResidualObservationRead,
)
from app.schemas.market_trend import MarketTrendParameters

if TYPE_CHECKING:
    from wealth_quant.providers.tushare import TushareProvider
    from wealth_quant.providers.tushare.market_monitor import (
        EqualWeightPoint,
        EqualWeightSample,
        EquityListing,
        EquityMarketSession,
    )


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
_SERIES_CACHE = "wealth-os:market-monitor:v2"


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
    adapter = _tushare_market_source_identity()[:16]
    namespace = f"{_SERIES_CACHE}:bars-monthly:{adapter}:{source.key}:{kind}:{symbol}"

    def fetch(first: date, last: date) -> list[MarketMonitorBar] | None:
        try:
            return [
                MarketMonitorBar.model_validate(bar)
                for bar in market_daily_bars(source.provider(), kind, symbol, first, last)
            ]
        except (TushareProviderError, TypeError, ValueError, KeyError):
            return None

    return read_daily_series(result, namespace, start, end, now_china(), fetch)


def market_series(
    symbol: str,
    kind: MarketKind,
    days: int,
    *,
    trend: MarketTrendParameters | None = None,
    adjustment: MarketPriceAdjustment = "raw",
) -> MarketMonitorSeries:
    today = now_china().date()
    return _chart_series(
        symbol, kind, today - timedelta(days=days - 1), today, trend, adjustment=adjustment
    )


def market_observation(
    symbol: str,
    kind: MarketKind,
    *,
    industry_at: Callable[[date], FinancialMembershipRead | None] | None = None,
) -> MarketObservationRead:
    from wealth_quant.features.daily_observation import (
        daily_price_observation,
        daily_residual_observation,
    )

    benchmark = "000300.SH"
    today = now_china().date()
    start = today - timedelta(days=240 if industry_at else 152)
    source = _enabled_source()
    series = _market_series(symbol, kind, start, today, source)
    response = MarketObservationRead(
        source=series.source, status=series.status, benchmark_symbol=benchmark
    )
    if not series.rows:
        return response
    reference = _market_series(benchmark, "index", start, today, source)

    primary_bars = observation_bars(series.rows)
    reference_bars = (
        observation_bars(reference.rows) if reference.status == series.status == "ok" else []
    )
    native = daily_price_observation(primary_bars, reference_bars)
    response.benchmark_status = reference.status
    if native is not None:
        response.observation = MarketPriceObservationRead.model_validate(native)
    if industry_at is None or native is None:
        return response
    membership = industry_at(native.trade_date)
    if membership is None or membership.object.code is None:
        response.residual = MarketResidualObservationRead(status="missing_industry")
        return response
    code = membership.object.code
    sector = _market_series(code, "index", start, native.trade_date, source)
    residual = daily_residual_observation(
        primary_bars,
        reference_bars,
        observation_bars(sector.rows) if sector.status == "ok" else (),
        membership_start=membership.valid_from,
    )
    status: Literal["ok", "insufficient_history"] = (
        "ok"
        if residual.momentum20 is not None or residual.reversal10 is not None
        else "insufficient_history"
    )
    response.residual = MarketResidualObservationRead(
        status=status,
        industry_symbol=code,
        industry_name=membership.object.name,
        **asdict(residual),
    )
    return response


def observation_bars(rows: Sequence[MarketMonitorBar]) -> list[ChartBar]:
    return [ChartBar(**row.model_dump(exclude={"trend"})) for row in rows]


def market_listing_date(symbol: str, kind: MarketKind) -> date | None:
    profile = market_instrument_detail(symbol, kind, "profile")
    fields = {"list_date", "base_date"} if kind == "index" else {"list_date"}
    for field in profile.fields:
        if field.code in fields and isinstance(field.value, str):
            with suppress(ValueError):
                return date.fromisoformat(field.value)
    return None


def _chart_series(
    symbol: str,
    kind: MarketKind,
    visible_start: date,
    end: date,
    trend: MarketTrendParameters | None,
    *,
    include_analytics: bool = True,
    period: ChartBarPeriod = "day",
    adjustment: MarketPriceAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> MarketMonitorSeries:
    start = (
        visible_start - timedelta(days=max(152, market_chart_warmup_days(trend)) if trend else 0)
        if period == "day"
        else chart_warmup_start(visible_start, period, trend)
    )
    source = _enabled_source()
    if symbol == "881001.WI" and kind == "index":
        result = _wind_series(start, end)
    else:
        result = _market_series(symbol, kind, start, end, source)
    if adjustment != "raw":
        result = project_adjusted_market_series(
            result,
            source,
            adjustment,
            adjustment_anchor,
            listing_date=market_listing_date,
            visible_start=visible_start,
        )
    if not result.rows or (period == "day" and not trend):
        return result
    rows = result.rows
    if period != "day":
        if result.status == "delayed":
            return result.model_copy(update={"rows": [], "status": "unavailable"})
        aggregated = aggregate_chart_bars(
            [ChartBar(**row.model_dump(exclude={"trend"})) for row in rows], period
        )
        rows = [MarketMonitorBar.model_validate(bar) for bar in aggregated]
    closes = [bar.close for bar in rows]
    trends = project_market_trends(closes, trend) if trend else [None] * len(rows)
    visible_rows = [
        bar.model_copy(update={"trend": indicators})
        for bar, indicators in zip(rows, trends, strict=True)
        if bar.trade_date >= visible_start
    ]
    status = "empty" if not visible_rows and result.status == "ok" else result.status
    return result.model_copy(
        update={
            "rows": visible_rows,
            "status": status,
            "analytics": project_price_analytics(closes)
            if visible_rows and include_analytics and trend
            else None,
        }
    )


def market_history_page(
    symbol: str,
    kind: MarketKind,
    before: date | None,
    *,
    trend: MarketTrendParameters | None = None,
    period: ChartBarPeriod = "day",
    adjustment: MarketPriceAdjustment = "raw",
    adjustment_anchor: date | None = None,
) -> MarketHistoryPageRead:
    """按互不重叠的日期段返回历史行情，每页指标复用标准预热和日线缓存。"""
    today = now_china().date()
    if before is not None and before <= today and before > CHART_HISTORY_FIRST:
        before = chart_period_start(before, period)
    if before is not None and before <= CHART_HISTORY_FIRST:
        return MarketHistoryPageRead(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="empty",
            rows=[],
            adjustment=adjustment,
            adjustment_anchor=adjustment_anchor,
        )
    end = min(today, before - timedelta(days=1)) if before is not None else today
    start = chart_history_start(end, period)
    series = _chart_series(
        symbol,
        kind,
        start,
        end,
        trend,
        include_analytics=before is None and period == "day",
        period=period,
        adjustment=adjustment,
        adjustment_anchor=adjustment_anchor,
    )
    page = MarketHistoryPageRead.model_validate(series, from_attributes=True)
    if (
        start == CHART_HISTORY_FIRST
        or series.status not in {"ok", "delayed", "empty"}
        or series.adjustment_status == "partial"
    ):
        return page
    if series.rows:
        page.next_before = start
    elif before is not None and series.status == "empty":
        # 停牌等原因可能造成整页无成交，已知上市区间仍可继续向前查找。
        listed = market_listing_date(symbol, kind)
        if listed is not None and listed < start:
            page.next_before = start
    return page


def market_instrument_detail(
    symbol: str, kind: MarketKind, section: MarketDetailSection
) -> InstrumentMarketDetailRead:
    from wealth_quant.providers.tushare import TushareErrorKind, TushareProviderError
    from wealth_quant.providers.tushare.instrument_details import instrument_details
    from wealth_quant.providers.tushare.market_monitor import equity_listing_names
    from wealth_quant.providers.wind_index import WIND_ALL_A, wind_all_a_profile

    wind = kind == "index" and symbol == WIND_ALL_A
    wind_profile = wind and section == "profile"
    wind_access = standard_data_admission("wind_all_a_profile") if wind_profile else None
    if wind_profile and wind_access is None:
        return InstrumentMarketDetailRead(source="Wind", status="unconfigured")
    source = None if wind_profile else _enabled_source()
    as_of = now_china().date()
    listing_board = stock_listing_board(symbol) if kind == "stock" else None
    if wind and (section == "metrics" or (section == "reports" and source is None)):
        return InstrumentMarketDetailRead(source="Wind", status="unsupported")
    if source is None and not wind:
        return InstrumentMarketDetailRead(status="unconfigured", listing_board=listing_board)
    scope = source.key if source else wind_access.cache_key if wind_access else "unconfigured"
    if kind == "index" and section == "reports":
        sse_access = standard_data_admission("sse_b_share_reference")
        scope += f":{sse_access.cache_key if sse_access else 'sse-unconfigured'}"
    cache_version = "detail"
    if kind == "index" and section == "reports":
        cache_version = "detail:v4"
    elif kind == "stock" and section == "profile":
        cache_version = "detail:stock-profile:v2"
    key = f"{_SERIES_CACHE}:{cache_version}:{scope}:{kind}:{symbol}:{section}:{as_of}"
    schema = TypeAdapter(InstrumentMarketDetailRead)
    cached = _read_cache(key, schema)
    if cached is not None:
        return cached
    with refresh_lock(key) as acquired:
        cached = _read_cache(key, schema)
        if cached is not None:
            return cached
        if not acquired:
            return InstrumentMarketDetailRead(status="unavailable", listing_board=listing_board)
        block = None
        board_by_symbol: dict[str, str | None] = {}
        result = (
            InstrumentMarketDetailRead(source="Wind", status="unsupported")
            if wind and section == "reports"
            else InstrumentMarketDetailRead(status="empty")
        )
        if source is not None:
            configured = source

            def load_names() -> dict[str, str]:
                listings = read_market_listings(configured)
                board_by_symbol.update((item.symbol, item.board) for item in listings)
                return equity_listing_names(listings)

            try:
                block = instrument_details(
                    configured.provider(),
                    kind,
                    symbol,
                    section,
                    as_of,
                    load_equity_names=load_names,
                )
            except TushareProviderError as error:
                result.status = (
                    "permission" if error.kind == TushareErrorKind.PERMISSION else "unavailable"
                )
            except (TypeError, ValueError, KeyError):
                result.status = "unavailable"
        if wind_access is not None:
            try:
                block = wind_all_a_profile()
            except (OSError, TypeError, ValueError, KeyError):
                result = InstrumentMarketDetailRead(source="Wind", status="unavailable")
        if block and (block.fields or block.constituents or block.nav_history):
            if any(
                member.name is None
                and member.symbol.startswith("900")
                and member.symbol.endswith(".SH")
                for member in block.constituents
            ):
                with suppress(OSError, TypeError, ValueError, KeyError):
                    names = _read_sse_b_share_names()
                    block = replace(
                        block,
                        constituents=tuple(
                            replace(member, name=names.get(member.symbol))
                            if member.name is None
                            else member
                            for member in block.constituents
                        ),
                    )
            result = InstrumentMarketDetailRead.model_validate({**asdict(block), "status": "ok"})
        if kind == "stock":
            market = next((field.value for field in result.fields if field.code == "market"), None)
            result.listing_board = stock_listing_board(
                symbol, market if isinstance(market, str) else None
            )
        for member in result.constituents:
            member.listing_board = stock_listing_board(
                member.symbol, board_by_symbol.get(member.symbol)
            )
        missing_names = any(member.name is None for member in result.constituents)
        ttl = 21_600 if section in ("profile", "reports") and not missing_names else 900
        _write_cache(key, result.model_dump_json(), ttl if result.status == "ok" else 30)
        return result


def _read_sse_b_share_names() -> dict[str, str]:
    from wealth_quant.providers.sse_reference import sse_b_share_names

    admission = standard_data_admission("sse_b_share_reference")
    if admission is None:
        return {}
    key = f"{_SERIES_CACHE}:{admission.cache_key}:{now_china().date()}"
    schema = TypeAdapter(dict[str, str])
    names = _read_cache(key, schema)
    if names is not None:
        return names
    names = sse_b_share_names()
    _write_cache(key, schema.dump_json(names), 86_400)
    return names


def _wind_series(start: date, end: date) -> MarketMonitorSeries:
    from wealth_quant.providers.wind_index import wind_all_a_daily_bars

    admission = standard_data_admission("wind_all_a_daily_bars")
    if admission is None:
        return MarketMonitorSeries(
            symbol="881001.WI", kind="index", source="Wind", status="unconfigured", rows=[]
        )
    today = now_china().date()
    start = max(start, end - timedelta(days=365))
    namespace = f"{_SERIES_CACHE}:{admission.cache_key}:1y"
    key = f"{namespace}:{today}"
    schema = TypeAdapter(MarketMonitorSeries)

    def visible(series: MarketMonitorSeries) -> MarketMonitorSeries:
        rows = [row for row in series.rows if start <= row.trade_date <= end]
        status = series.status if rows or series.status != "ok" else "empty"
        return series.model_copy(update={"rows": rows, "status": status})

    cached = _read_cache(key, schema)
    if cached is not None:
        return visible(cached)
    with refresh_lock(key) as acquired:
        cached = _read_cache(key, schema)
        if cached is not None:
            return visible(cached)
        result = MarketMonitorSeries(
            symbol="881001.WI", kind="index", source="Wind", status="unavailable", rows=[]
        )
        fallback = _read_cache(f"{namespace}:last-good", schema)
        if not acquired:
            return (
                visible(fallback.model_copy(update={"status": "delayed"})) if fallback else result
            )
        try:
            result.rows = [
                MarketMonitorBar.model_validate(bar)
                for bar in wind_all_a_daily_bars(today - timedelta(days=365), today)
            ]
            result.status = "ok" if result.rows else "empty"
            if result.rows:
                _write_cache(f"{namespace}:last-good", result.model_dump_json(), 86_400 * 7)
        except (OSError, TypeError, ValueError, KeyError, AttributeError):
            if fallback:
                result = fallback.model_copy(update={"status": "delayed"})
        _write_cache(key, result.model_dump_json(), _FRESH_SECONDS if result.status == "ok" else 45)
        return visible(result)


def market_overview() -> MarketMonitorRead:
    today = now_china().date()
    source = _enabled_source()
    wind_access = standard_data_admission("wind_all_a_daily_bars")
    wind_scope = wind_access.cache_key if wind_access else "wind-unconfigured"
    scope = source.key if source else "unconfigured"
    key = f"{_SERIES_CACHE}:overview-board:{scope}:{wind_scope}:{today}"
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
            _wind_series(start, today)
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


def read_market_calendar(source: _Source, start: date, end: date) -> tuple[date, ...]:
    from wealth_quant.providers.tushare.market_monitor import market_open_dates

    schema = TypeAdapter(tuple[date, ...])
    days: list[date] = []
    for year in range(start.year, end.year + 1):
        key = f"{_SERIES_CACHE}:calendar:{source.key}:{year}"
        dates = _read_cache(key, schema)
        if dates is None:
            with refresh_lock(key) as acquired:
                dates = _read_cache(key, schema)
                if dates is None:
                    if not acquired:
                        raise ValueError("交易日历正在更新，请稍后重试。")
                    dates = market_open_dates(
                        source.provider(), date(year, 1, 1), date(year, 12, 31)
                    )
                    if dates:
                        ttl = 86_400 if year >= now_china().year else 86_400 * 30
                        _write_cache(key, schema.dump_json(dates), ttl)
        days.extend(day for day in dates if start <= day <= end)
    return tuple(days)


def read_market_listings(source: _Source) -> tuple[EquityListing, ...]:
    from wealth_quant.providers.tushare.market_monitor import EquityListing, market_equity_listings

    today = now_china().date()
    key = f"{_SERIES_CACHE}:equal:{source.key}:listings:v3:{today}"
    schema = TypeAdapter(tuple[EquityListing, ...])
    listings = _read_cache(key, schema)
    if listings is not None:
        return listings
    with refresh_lock(key) as acquired:
        listings = _read_cache(key, schema)
        if listings is not None:
            return listings
        if not acquired:
            raise ValueError("股票上市及退市清单正在更新，请稍后重试。")
        listings = market_equity_listings(source.provider())
        _write_cache(key, schema.dump_json(listings), 86_400)
        return listings


def market_equal_weight_constituents(day: date | None) -> InstrumentMarketDetailRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import (
        EqualWeightSample,
        equal_weight_constituents,
        equity_listing_names,
    )

    source = _enabled_source()
    if source is None:
        return InstrumentMarketDetailRead(status="unconfigured")
    if day is None or not EQUAL_WEIGHT_START <= day <= now_china().date():
        return InstrumentMarketDetailRead(status="empty")
    key = f"{_SERIES_CACHE}:equal:{source.key}:constituents:v2:{day}"
    schema = TypeAdapter(InstrumentMarketDetailRead)
    cached = _read_cache(key, schema)
    if cached is not None:
        return cached
    with refresh_lock(key) as acquired:
        cached = _read_cache(key, schema)
        if cached is not None:
            return cached
        if not acquired:
            return InstrumentMarketDetailRead(status="unavailable")
        try:
            session = read_cached_equity_sessions(source, (day,)).get(day)
            if session is None:
                namespace = f"{_SERIES_CACHE}:equal:{source.key}"
                sample = _read_cache(f"{namespace}:sample:{day}", TypeAdapter(EqualWeightSample))
                if sample is None or sample.trade_date != day:
                    return InstrumentMarketDetailRead(status="empty")
                session = read_equity_session(
                    namespace, day, source.provider(), read_market_listings(source)
                )
                if session.equal_weight() != sample:
                    return InstrumentMarketDetailRead(status="unavailable")
        except (RedisError, TushareProviderError, TypeError, ValueError, KeyError):
            return InstrumentMarketDetailRead(status="unavailable")
        names: dict[str, str] = {}
        boards: dict[str, str | None] = {}
        try:
            listings = read_market_listings(source)
            names = equity_listing_names(listings)
            boards = {item.symbol: item.board for item in listings}
        except (TushareProviderError, TypeError, ValueError, KeyError):
            pass
        block = equal_weight_constituents(session, names)
        result = InstrumentMarketDetailRead.model_validate(
            {**asdict(block), "status": "ok" if block.constituents else "empty"}
        )
        for member in result.constituents:
            member.listing_board = stock_listing_board(member.symbol, boards.get(member.symbol))
        _write_cache(
            key,
            result.model_dump_json(),
            900 if any(member.name is None for member in result.constituents) else 21_600,
        )
        return result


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
    require_closes: bool = False,
    require_volumes: bool = False,
) -> EquityMarketSession:
    from wealth_quant.providers.tushare.market_monitor import (
        enrich_equity_market_amounts,
        market_equity_session,
    )

    key = equity_session_key(namespace, day)
    lock = Lock(_cache(), f"{key}:fill", timeout=30, blocking_timeout=12)
    acquired = False

    def complete(sample: EquityMarketSession) -> bool:
        return (
            (not require_amounts or sample.amounts_cny is not None)
            and (not require_closes or sample.closes is not None)
            and (not require_volumes or sample.volumes_shares is not None)
        )

    try:
        cached = decode_equity_session(cast(bytes | None, _cache().get(key)))
        if cached is not None and complete(cached):
            return cached
        acquired = lock.acquire()
        if not acquired:
            raise ValueError("全市场行情正在核验。")
        cached = decode_equity_session(cast(bytes | None, _cache().get(key)))
        if cached is not None:
            if complete(cached):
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


@lru_cache(maxsize=1)
def _tushare_market_source_identity() -> str:
    from wealth_quant.providers.tushare import market_monitor

    return digest(Path(market_monitor.__file__)) if market_monitor.__file__ else "unavailable"


def project_equal_weight_samples(
    samples: Sequence[EqualWeightSample],
    *,
    anchor_date: date | None = None,
    anchor_level: float = 1000.0,
) -> tuple[EqualWeightPoint, ...]:
    from wealth_quant.providers.tushare.market_monitor import EqualWeightPoint, chain_equal_weight

    if not samples:
        return ()
    return cached_projection(
        "equal-weight-chain:v2",
        (
            _tushare_market_source_identity(),
            [asdict(sample) for sample in samples],
            anchor_date,
            anchor_level,
        ),
        TypeAdapter(tuple[EqualWeightPoint, ...]),
        lambda: chain_equal_weight(samples, anchor_date=anchor_date, anchor_level=anchor_level),
    )


def market_equal_weight() -> MarketEqualWeightRead:
    from wealth_quant.providers.tushare import TushareProviderError
    from wealth_quant.providers.tushare.market_monitor import EqualWeightSample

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
    sample_schema = TypeAdapter(EqualWeightSample)
    samples = []
    lock = Lock(_cache(), f"{namespace}:fill", timeout=90, blocking_timeout=0)
    try:
        days = read_market_calendar(source, EQUAL_WEIGHT_START, today)
        if not days:
            return result
        listing = None
        loaded = 0
        keys = [f"{namespace}:sample:{day}" for day in days]
        known = read_cache_batch(keys, sample_schema)
        for day, key in zip(days, keys, strict=True):
            result.pending_date = day
            sample = known.get(key)
            if sample is not None and sample.trade_date != day:
                sample = None
            if sample is None:
                if loaded == 8 or (not lock.owned() and not lock.acquire()):
                    result.status = "loading"
                    break
                sample = _read_cache(key, sample_schema)
                if sample is not None and sample.trade_date == day:
                    samples.append(sample)
                    continue
                if _read_cache(f"{key}:pending", TypeAdapter(bool)):
                    break
                if listing is None:
                    listing = read_market_listings(source)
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
        EqualWeightPointRead.model_validate(point)
        for point in project_equal_weight_samples(samples)
    ]
    return result
