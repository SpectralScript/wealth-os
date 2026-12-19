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
from wealth_quant.features.chart_live_period import reconcile_live_chart_period

from app.core.canonical import stable_hash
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
    chart_followup_end,
    chart_history_start,
    chart_warmup_start,
    completed_chart_through,
    project_candle_pattern_tags,
    project_chart_trends,
    project_price_analytics,
    project_price_structure,
    project_trend_stage_tags,
)
from app.infrastructure.wealth_quant.market_chart_adjustment import project_adjusted_market_series
from app.infrastructure.wealth_quant.market_directory_cache import (
    DailyDirectory,
    read_daily_directory,
)
from app.infrastructure.wealth_quant.market_live_daily import (
    NATIVE_LONG_PERIODS,
    defer_native_reconciliation,
    intraday_projection_scope,
    read_closing_volume_forecast,
    read_current_chart_bars,
    read_live_daily,
    resolve_live_chart_window,
)
from app.infrastructure.wealth_quant.market_price_phases import project_price_phases
from app.infrastructure.wealth_quant.market_series_cache import read_daily_series
from app.infrastructure.wealth_quant.market_turnover import (
    project_turnover_averages,
    project_volume_price,
)
from app.infrastructure.wealth_quant.source import digest
from app.infrastructure.wealth_quant.stock_listing import stock_listing_board
from app.schemas.instrument_market_details import InstrumentMarketDetailRead, MarketDetailSection
from app.schemas.market_monitor import (
    ComparisonIndex,
    EqualWeightPointRead,
    IndexComparisonRead,
    MarketBenchmarkGroup,
    MarketBenchmarkRead,
    MarketEqualWeightRead,
    MarketHistoryPageRead,
    MarketKind,
    MarketLivePeriodRead,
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


IndexPublisherType = Literal["exchange_or_index_provider", "third_party"]


@dataclass(frozen=True, slots=True)
class Benchmark:
    symbol: str
    name: str
    group: MarketBenchmarkGroup
    focus: str
    publisher_type: IndexPublisherType = "exchange_or_index_provider"


BENCHMARKS = (
    Benchmark("000001.SH", "上证指数", "market", "沪市整体趋势"),
    Benchmark("399001.SZ", "深证成指", "market", "深市代表性股票"),
    Benchmark("881001.WI", "万得全 A", "market", "A 股整体趋势", publisher_type="third_party"),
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

_OVERVIEW_BENCHMARKS = {item.symbol: item for item in BENCHMARKS}

# 市场板块只列综合指数和发布机构的主要宽基。相同指数的不同发布代码只保留一条。
BROAD_BENCHMARKS = (
    _OVERVIEW_BENCHMARKS["000001.SH"],
    _OVERVIEW_BENCHMARKS["399001.SZ"],
    Benchmark("399106.SZ", "深证综指", "market", "深市整体表现"),
    _OVERVIEW_BENCHMARKS["000985.CSI"],
    Benchmark("930903.CSI", "中证 A 股", "market", "沪深北符合条件的 A 股"),
    Benchmark("399317.SZ", "国证 A 指", "market", "沪深北 A 股整体表现"),
    _OVERVIEW_BENCHMARKS["881001.WI"],
    _OVERVIEW_BENCHMARKS["000300.SH"],
    _OVERVIEW_BENCHMARKS["000905.SH"],
    Benchmark("000906.SH", "中证 800", "size", "覆盖沪深 300 与中证 500 的样本"),
    _OVERVIEW_BENCHMARKS["000852.SH"],
    _OVERVIEW_BENCHMARKS["932000.CSI"],
    Benchmark("930050.CSI", "中证 A50", "size", "各行业代表性大盘龙头"),
    Benchmark("000903.SH", "中证 A100", "size", "行业代表性较强的 100 只核心证券"),
    _OVERVIEW_BENCHMARKS["000510.SH"],
    Benchmark("399310.SZ", "国证 A50", "size", "行业代表性大盘股"),
    Benchmark("399311.SZ", "国证 1000", "size", "跨市场规模宽基"),
    Benchmark("399303.SZ", "国证 2000", "size", "跨市场小盘股"),
    Benchmark("000016.SH", "上证 50", "exchange", "沪市大型代表性企业"),
    Benchmark("000010.SH", "上证 180", "exchange", "沪市大盘宽基"),
    Benchmark("000009.SH", "上证 380", "exchange", "沪市中盘宽基"),
    Benchmark("950580.CSI", "上证 580", "exchange", "沪市小盘宽基"),
    Benchmark("399850.SZ", "深证 50", "exchange", "深市大型代表性企业"),
    Benchmark("399330.SZ", "深证 100", "exchange", "深市核心宽基"),
    Benchmark("399750.SZ", "深主板 50", "exchange", "深市主板代表性企业"),
    Benchmark("000680.SH", "科创综指", "exchange", "科创板整体全收益表现"),
    replace(_OVERVIEW_BENCHMARKS["000688.SH"], group="exchange"),
    Benchmark("000698.SH", "科创 100", "exchange", "科创板中等规模证券"),
    Benchmark("000699.SH", "科创 200", "exchange", "科创板较小规模证券"),
    Benchmark("399102.SZ", "创业板综", "exchange", "创业板综合价格表现"),
    Benchmark("399006.SZ", "创业板指", "exchange", "创业板大型代表性企业"),
    Benchmark("399673.SZ", "创业板 50", "exchange", "创业板高流动性代表性企业"),
    Benchmark("399019.SZ", "创业 200", "exchange", "创业板中盘宽基"),
    Benchmark("399012.SZ", "创业 300", "exchange", "覆盖创业板指与创业 200 的样本"),
    Benchmark("399020.SZ", "创业 500", "exchange", "创业板小盘宽基"),
)
_BROAD_CATALOG_KEY = (
    f"broad-indices:{stable_hash([asdict(item) for item in BROAD_BENCHMARKS]).value[:16]}"
)
EQUAL_WEIGHT_START = date(2026, 11, 1)
_FRESH_SECONDS = 240
_HISTORY_SECONDS = 86_400 * 400
_SERIES_CACHE = "wealth-os:market-monitor:v2"
_MARKET_SERIES = TypeAdapter(MarketMonitorSeries)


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


def index_comparison(symbol: ComparisonIndex, start: date, end: date) -> IndexComparisonRead:
    """只投影已准入的指数日线，不参与策略决策或账户估值。"""
    from wealth_quant.strategy.series.api import index_net_values

    series = _market_series(symbol, "index", start, end, _enabled_source())
    previous, values = index_net_values(
        start,
        (
            (bar.trade_date, bar.close, bar.previous_close)
            for bar in series.rows
            if bar.trade_date <= end
        ),
    )
    return IndexComparisonRead(
        symbol=symbol,
        source="TuShare",
        status=series.status,
        used_previous_close=previous,
        values={day.isoformat(): nav for day, nav in values},
    )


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
    return [
        ChartBar(
            **row.model_dump(
                exclude={
                    "trend", "candle_patterns", "trend_stages", "price_structure",
                    "turnover_averages", "volume_price", "price_phase",
                }
            )
        )
        for row in rows
    ]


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
    live_day: bool = False,
    summary_only: bool = False,
    include_volume_forecast: bool = False,
) -> MarketMonitorSeries:
    start = visible_start if summary_only else chart_warmup_start(
        visible_start, period, trend, chart_annotations=True,
    )
    if not summary_only and period == "day" and trend:
        start = max(CHART_HISTORY_FIRST, min(start, visible_start - timedelta(days=152)))
    source = _enabled_source()

    def read(first: date, last: date) -> MarketMonitorSeries:
        if symbol == "881001.WI" and kind == "index":
            return _wind_series(first, last)
        return _market_series(symbol, kind, first, last, source)

    official = read(start, end)
    now = now_china()
    window = None
    if live_day and end == now.date() and source is not None and official.source == "TuShare":
        latest = official.rows[-1].trade_date if official.rows else None
        window, refresh_at = resolve_live_chart_window(symbol, kind, latest, now)
        official.live_refresh_at = refresh_at

    current = official
    if window is not None:
        daily = read_live_daily(window)
        if daily.row is not None and daily.observation is not None:
            earlier = [row for row in official.rows if row.trade_date < daily.row.trade_date]
            current = official.model_copy(update={
                "rows": [*earlier, daily.row],
                "status": "ok" if summary_only or official.status in {"ok", "empty"} else "delayed",
                "live_daily": daily.observation,
            })
    if (live_day or summary_only) and current.rows:
        current = current.model_copy(update={"latest_daily": current.rows[-1]})
    if summary_only:
        if include_volume_forecast and window is not None and current.live_daily is not None:
            current.volume_forecast = read_closing_volume_forecast(window, current.live_daily)
        return current.model_copy(update={"rows": current.rows[-1:]})

    def project(result: MarketMonitorSeries) -> MarketMonitorSeries:
        if adjustment != "raw":
            return project_adjusted_market_series(
                result, source, adjustment, adjustment_anchor,
                listing_date=market_listing_date, visible_start=visible_start,
                live_day=now.date() if live_day else None,
            )
        return result

    result = current
    period_bars: list[ChartBar] | None = None
    native_period = NATIVE_LONG_PERIODS.get(period)
    if window is not None and window.market_open and native_period is not None:
        basis: Literal["raw", "forward_adjusted"] = (
            "raw" if adjustment == "raw" or kind == "index" else "forward_adjusted"
        )
        adjusted = project(official)
        compatible = adjusted.adjustment_status in {None, "ok", "partial"}
        if official.status in {"ok", "empty"} and compatible:
            published = aggregate_chart_bars(observation_bars(adjusted.rows), period)
            bucket = chart_period_start(window.day, period)
            historical = [
                row for row in published if chart_period_start(row.trade_date, period) < bucket
            ]
            bypass = (basis != "raw" and not historical) or defer_native_reconciliation(
                window, native_period, adjustment, adjusted.adjustment_anchor,
            )
            native = None if bypass else read_current_chart_bars(window, native_period, basis)
            if native is not None:
                snapshot, admission = native
                native_bar = reconcile_live_chart_period(
                    [ChartBar(
                        row.trade_date, row.open, row.high, row.low, row.close,
                        row.previous_close, row.volume, row.amount,
                    ) for row in snapshot.bars],
                    published, window.day, period, rebase=basis != "raw",
                )
                if native_bar is None:
                    if not snapshot.delayed:
                        defer_native_reconciliation(
                            window, native_period, adjustment, adjusted.adjustment_anchor,
                            record=True,
                        )
                else:
                    period_bars = [*historical, native_bar]
                    result = adjusted.model_copy(update={
                        "status": "ok",
                        "latest_daily": current.latest_daily,
                        "live_daily": current.live_daily,
                        "live_period": MarketLivePeriodRead(
                            trade_date=window.day, period=native_period,
                            source_id=admission.source_id,
                            source_revision=admission.source_revision,
                            observed_at=snapshot.observed_at, market_open=window.market_open,
                            delayed=snapshot.delayed,
                        ),
                    })
    if result is current:
        result = project(current)
    if not result.rows and period_bars is None:
        return result
    rows = result.rows
    bars = observation_bars(rows)
    if period != "day":
        if result.status == "delayed":
            return result.model_copy(update={"rows": [], "status": "unavailable"})
        bars = period_bars if period_bars is not None else aggregate_chart_bars(bars, period)
        rows = [MarketMonitorBar.model_validate(bar) for bar in bars]
    closes = [bar.close for bar in rows]
    turnover = project_turnover_averages(bars)
    today = now.date()
    followup = []
    context_end = min(today, chart_followup_end(end, period))
    if end < context_end and result.status == "ok":
        later = read(end + timedelta(days=1), context_end)
        if later.status == "ok" and adjustment != "raw":
            later = project_adjusted_market_series(
                later, source, adjustment, result.adjustment_anchor,
                listing_date=market_listing_date, visible_start=end + timedelta(days=1),
            )
        if later.status == "ok" and later.adjustment_status in {None, "ok"}:
            followup_rows = [row for row in later.rows if end < row.trade_date <= context_end]
            followup = aggregate_chart_bars(observation_bars(followup_rows), period)
    closed = today if now.hour >= 17 else today - timedelta(days=1)
    live = result.live_period or result.live_daily
    if live is not None:
        closed = min(closed, live.trade_date - timedelta(days=1))
    complete_through = completed_chart_through(closed, period)
    context = [*bars, *followup]
    volume_price = project_volume_price(context, complete_through)
    trends = (
        project_chart_trends(context, trend, complete_through=complete_through)
        if trend else [None] * len(context)
    )
    patterns = project_candle_pattern_tags(context, complete_through=complete_through)
    price_phases = project_price_phases(
        context, volume_price, patterns, complete_through=complete_through,
        adjusted_basis=adjustment != "raw" and result.adjustment_status in {"ok", "partial"},
    ) if kind == "stock" and period == "day" else None
    stage_tags = project_trend_stage_tags(context, complete_through=complete_through)
    structures = project_price_structure(
        context, trends, patterns, complete_through=complete_through
    )
    visible_rows = [
        bar.model_copy(update={
            "trend": trends[index], "candle_patterns": patterns[index],
            "trend_stages": stage_tags[index], "price_structure": structures[index],
            "turnover_averages": turnover[index],
            "volume_price": volume_price[index],
            "price_phase": price_phases[index] if price_phases is not None else None,
        })
        for index, bar in enumerate(rows)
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
    live_day: bool = False,
    summary_only: bool = False,
    include_volume_forecast: bool = False,
) -> MarketHistoryPageRead:
    """按互不重叠的日期段返回历史行情，每页指标复用标准预热和日线缓存。"""
    now = now_china()
    today = now.date()
    if summary_only:
        summary = _chart_series(
            symbol, kind, max(CHART_HISTORY_FIRST, today - timedelta(days=31)), today, None,
            include_analytics=False, live_day=live_day, summary_only=True,
            include_volume_forecast=include_volume_forecast,
        )
        return MarketHistoryPageRead.model_validate(summary, from_attributes=True)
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
    live = live_day and before is None

    def calculate() -> MarketMonitorSeries:
        return _chart_series(
            symbol, kind, start, end, trend,
            include_analytics=before is None and period == "day",
            period=period, adjustment=adjustment, adjustment_anchor=adjustment_anchor,
            live_day=live,
        )

    scope = intraday_projection_scope(symbol, kind, now) if live else None
    source = _enabled_source() if scope is not None else None
    series = cached_projection(
        "market-chart-live-head:v6",
        (
            source.key, scope, symbol, kind, start, end, now.replace(second=0, microsecond=0),
            period, adjustment, adjustment_anchor, asdict(trend) if trend else None,
        ),
        _MARKET_SERIES,
        calculate,
        ttl=90,
    ) if source is not None else calculate()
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
    symbol: str, kind: MarketKind, section: MarketDetailSection, *, as_of: date | None = None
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
    as_of = as_of or now_china().date()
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

    def with_classification(result: InstrumentMarketDetailRead) -> InstrumentMarketDetailRead:
        from app.infrastructure.wealth_quant.market_industry_directory import (
            read_industry_directory,
            stock_industry,
        )

        if source is None:
            return result
        if kind == "stock" and section == "profile":
            from app.infrastructure.wealth_quant.market_stock_themes import (
                read_stock_theme_directory,
                stock_theme_memberships,
            )

            directory = read_industry_directory(source)
            return result.model_copy(
                update={
                    "industry": stock_industry(directory, symbol),
                    "stock_themes": stock_theme_memberships(
                        read_stock_theme_directory(source), symbol
                    ),
                }
            )
        if result.constituent_basis == "industry_membership" and result.observation_date:
            directory = read_industry_directory(source, result.observation_date)
            if directory.as_of is not None:
                return result.model_copy(
                    update={
                        "constituents": [
                            member.model_copy(
                                update={"industry": stock_industry(directory, member.symbol)}
                            )
                            if member.symbol in directory.stocks
                            else member
                            for member in result.constituents
                        ]
                    }
                )
        return result

    cached = _read_cache(key, schema)
    if cached is not None:
        return with_classification(cached)
    with refresh_lock(key) as acquired:
        cached = _read_cache(key, schema)
        if cached is not None:
            return with_classification(cached)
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
        return with_classification(result)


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


def market_overview(*, broad_only: bool = False) -> MarketMonitorRead:
    today = now_china().date()
    source = _enabled_source()
    wind_access = standard_data_admission("wind_all_a_daily_bars")
    wind_scope = wind_access.cache_key if wind_access else "wind-unconfigured"
    scope = source.key if source else "unconfigured"
    catalog = _BROAD_CATALOG_KEY if broad_only else "overview-board"
    key = f"{_SERIES_CACHE}:{catalog}:{scope}:{wind_scope}:{today}"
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
        benchmarks = BROAD_BENCHMARKS if broad_only else BENCHMARKS
        result = _load_market_overview(today, source, benchmarks)
        complete_statuses = {"ok", "unconfigured"} if broad_only else {"ok"}
        complete = all(item.status in complete_statuses for item in result.items)
        _write_cache(key, result.model_dump_json(), _FRESH_SECONDS if complete else 20)
        return result
    finally:
        if acquired:
            with suppress(RedisError):
                lock.release()


def _load_market_overview(
    today: date, source: _Source | None, benchmarks: tuple[Benchmark, ...],
) -> MarketMonitorRead:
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
            publisher_type=benchmark.publisher_type,
            source=series.source,
            status=series.status,
            trade_date=last.trade_date if last else None,
            close=last.close if last else None,
            previous_close=last.previous_close if last else None,
            recent_closes=[bar.close for bar in series.rows[-14:]],
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        items = list(pool.map(load_benchmark, benchmarks))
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


def read_market_listing_directory(
    source: _Source, *, allow_previous: bool = False
) -> DailyDirectory[tuple[EquityListing, ...]] | None:
    from wealth_quant.providers.tushare.market_monitor import EquityListing, market_equity_listings

    return read_daily_directory(
        f"{_SERIES_CACHE}:daily-listings:v1:{source.key}",
        TypeAdapter(tuple[EquityListing, ...]),
        lambda: market_equity_listings(source.provider()),
        allow_previous=allow_previous,
    )


def read_market_listings(source: _Source) -> tuple[EquityListing, ...]:
    directory = read_market_listing_directory(source)
    if directory is None:
        raise ValueError("当日股票上市及退市清单暂不可用，请稍后重试。")
    return directory.value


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
