"""将标准日行情和 WealthQuant 指标投影到同一日期轴。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date, timedelta
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from wealth_quant.features.candle_patterns import (
    CANDLE_PATTERN_LOOKAHEAD,
    CANDLE_PATTERN_LOOKBACK,
    CANDLE_PATTERN_RULES,
    annotate_candle_patterns,
)
from wealth_quant.features.chart_bars import (
    ChartBar,
    aggregate_chart_bars,
    chart_period_start,
    shift_chart_period,
)
from wealth_quant.features.chart_bars import ChartBarPeriod as ChartBarPeriod
from wealth_quant.features.chart_price_phases import PHASE_LOOKAHEAD, PHASE_LOOKBACK
from wealth_quant.features.chart_volume_price import VOLUME_PRICE_RULES, VOLUME_RANK
from wealth_quant.features.moving_average_patterns import (
    MA_PATTERN_LOOKAHEAD,
    MA_PATTERN_LOOKBACK,
    MA_PATTERN_RULES,
    annotate_moving_average_patterns,
)
from wealth_quant.features.price_structure import (
    PRICE_STRUCTURE_LOOKAHEAD,
    PRICE_STRUCTURE_LOOKBACK,
    PRICE_STRUCTURE_RULES,
    annotate_price_structure,
)
from wealth_quant.features.trend_stages import (
    TREND_STAGE_LOOKAHEAD,
    TREND_STAGE_LOOKBACK,
    TREND_STAGE_RULES,
    identify_trend_stages,
)

from app.application.fixed_data import FixedDataCorruptionError
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.market_turnover import (
    project_turnover_averages,
    project_volume_price,
)
from app.infrastructure.wealth_quant.source import digest
from app.schemas.fixed_data import MarketChartRowRead
from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_candle_patterns import CandlePatternRuleRead, CandlePatternTagRead
from app.schemas.market_moving_averages import (
    MovingAveragePatternRead,
    MovingAveragePatternRuleRead,
)
from app.schemas.market_price_structure import PriceStructurePointRead, PriceStructureRuleRead
from app.schemas.market_trend import MarketTrendParameters, MarketTrendPointRead
from app.schemas.market_trend_stages import TrendStageMarkRead, TrendStageRuleRead
from app.schemas.market_volume_price import VolumePriceRuleRead

if TYPE_CHECKING:
    from wealth_quant.features.chart_indicators import TrendChartSettings

_FIELDS = ("open", "high", "low", "close", "volume", "amount")
_TRENDS = TypeAdapter(list[MarketTrendPointRead])
_ANALYTICS = TypeAdapter(MarketPriceAnalyticsRead)
_CHART = TypeAdapter(list[MarketChartRowRead])
CHART_HISTORY_FIRST = date(1990, 1, 1)
_CHART_LOOKBACK = max(
    CANDLE_PATTERN_LOOKBACK, TREND_STAGE_LOOKBACK, PRICE_STRUCTURE_LOOKBACK, VOLUME_RANK,
)
_CHART_CONTEXT_DAYS = max(60, max(_CHART_LOOKBACK, PHASE_LOOKBACK) * 2 + 12)
CANDLE_PATTERN_CATALOG = tuple(
    CandlePatternRuleRead.model_validate(rule) for rule in CANDLE_PATTERN_RULES
)
_CANDLE_LABELS = {rule.code: rule.label for rule in CANDLE_PATTERN_CATALOG}
MA_PATTERN_CATALOG = tuple(
    MovingAveragePatternRuleRead.model_validate(rule) for rule in MA_PATTERN_RULES
)
TREND_STAGE_CATALOG = tuple(TrendStageRuleRead.model_validate(rule) for rule in TREND_STAGE_RULES)
_TREND_RULES = {rule.code: rule for rule in TREND_STAGE_CATALOG}
PRICE_STRUCTURE_CATALOG = tuple(
    PriceStructureRuleRead.model_validate(rule) for rule in PRICE_STRUCTURE_RULES
)
VOLUME_PRICE_CATALOG = tuple(
    VolumePriceRuleRead.model_validate(rule) for rule in VOLUME_PRICE_RULES
)
_PAGE_BARS: dict[ChartBarPeriod, int] = {
    "day": 184,
    "week": 105,
    "month": 72,
    "quarter": 40,
    "half_year": 24,
    "year": 16,
}


@lru_cache(maxsize=1)
def _indicator_source_identity() -> tuple[str, ...]:
    from wealth_quant.features import (
        candle_patterns,
        chart_bars,
        chart_indicators,
        chart_volume_context,
        chart_volume_price,
        moving_average_patterns,
        price_structure,
        trend_stage_rules,
        trend_stage_structures,
        trend_stages,
    )
    from wealth_quant.features.computation import ohlcv_indicators, technical_indicators

    return tuple(
        digest(Path(path))
        for path in (
            __file__,
            candle_patterns.__file__,
            trend_stages.__file__,
            trend_stage_rules.__file__,
            trend_stage_structures.__file__,
            chart_bars.__file__,
            chart_indicators.__file__,
            chart_volume_context.__file__,
            chart_volume_price.__file__,
            moving_average_patterns.__file__,
            price_structure.__file__,
            ohlcv_indicators.__file__,
            technical_indicators.__file__,
        )
        if path is not None
    )


def market_chart_settings(parameters: MarketTrendParameters) -> TrendChartSettings:
    from wealth_quant.features.chart_indicators import TrendChartSettings

    return TrendChartSettings(
        parameters.ma_windows,
        parameters.slope_windows,
        parameters.acc_windows,
        parameters.ma_tolerance,
        parameters.zero_tolerance,
    )


def market_chart_warmup_days(parameters: MarketTrendParameters) -> int:
    # 按自然日向前取数，为周末和休市留余量，返回时只投影可见区间。
    return 2 * market_chart_settings(parameters).longest_window + 30


def chart_history_start(
    end: date, period: ChartBarPeriod, floor: date = CHART_HISTORY_FIRST
) -> date:
    """从包含结束日的自然周期回溯，使分页边界不会切断同一根 K 线。"""
    return max(floor, shift_chart_period(end, period, 1 - _PAGE_BARS[period]))


def chart_warmup_start(
    start: date,
    period: ChartBarPeriod,
    trend: MarketTrendParameters | None,
    *,
    floor: date = CHART_HISTORY_FIRST,
    close_indicators: bool = False,
    chart_annotations: bool = False,
) -> date:
    if start <= floor:
        return floor
    ma_warmup = MA_PATTERN_LOOKBACK if trend and chart_annotations else 0
    if period == "day":
        days = max(
            market_chart_warmup_days(trend) + ma_warmup * 2 if trend else 0,
            _CHART_CONTEXT_DAYS if chart_annotations else 0,
        )
        return max(floor, start - timedelta(days=days))
    windows = max(
        20 if close_indicators else 0,
        market_chart_settings(trend).longest_window + ma_warmup if trend else 0,
        _CHART_LOOKBACK + 2 if chart_annotations else 0,
    )
    # 按自然周期预热。周线额外留量，避免连续休市周导致统计窗口不足。
    padding = windows + (windows // 6 if period == "week" else 0)
    if period in {"year", "half_year", "quarter", "month"}:
        year_month = (start.year - floor.year) * 12 + start.month - floor.month
        step = {"year": 12, "half_year": 6, "quarter": 3, "month": 1}[period]
        padding = min(padding, max(0, year_month // step + 1))
    return max(floor, shift_chart_period(start, period, -padding))


def chart_followup_end(last_visible: date, period: ChartBarPeriod) -> date:
    """给历史页保留有限的后续自然周期，返回含当天的读取上界。"""
    lookahead = max(
        CANDLE_PATTERN_LOOKAHEAD, MA_PATTERN_LOOKAHEAD, PRICE_STRUCTURE_LOOKAHEAD,
        TREND_STAGE_LOOKAHEAD,
    )
    if period == "day":
        return last_visible + timedelta(days=max(lookahead, PHASE_LOOKAHEAD) * 2 + 8)
    first_hidden = last_visible + timedelta(days=1)
    return shift_chart_period(first_hidden, period, lookahead + 2) - timedelta(days=1)


def completed_chart_through(as_of: date, period: ChartBarPeriod) -> date:
    """日线截止日由来源确定，较长周期按下一个自然周期开始后确认。"""
    if period == "day":
        return as_of
    return chart_period_start(as_of + timedelta(days=1), period) - timedelta(days=1)


def project_price_analytics(closes: Sequence[float | None]) -> MarketPriceAnalyticsRead:
    from wealth_quant.features.chart_indicators import price_chart_snapshot

    return cached_projection(
        "price-analytics:v1",
        (_indicator_source_identity(), list(closes)),
        _ANALYTICS,
        lambda: MarketPriceAnalyticsRead.model_validate(price_chart_snapshot(closes)),
    )


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def project_market_trends(
    closes: Sequence[float | None], parameters: MarketTrendParameters
) -> list[MarketTrendPointRead]:
    from wealth_quant.features.chart_indicators import trend_chart_indicators

    return cached_projection(
        "chart-trends:v1",
        (_indicator_source_identity(), list(closes), asdict(parameters)),
        _TRENDS,
        lambda: [
            MarketTrendPointRead.model_validate(point)
            for point in trend_chart_indicators(closes, market_chart_settings(parameters))
        ],
    )


def project_candle_pattern_tags(
    bars: Sequence[ChartBar], *, complete_through: date | None
) -> list[tuple[CandlePatternTagRead, ...]]:
    return [
        tuple(
            CandlePatternTagRead(label=_CANDLE_LABELS[mark.code], **asdict(mark)) for mark in tags
        )
        for tags in annotate_candle_patterns(bars, complete_through=complete_through)
    ]


def project_chart_trends(
    bars: Sequence[ChartBar], parameters: MarketTrendParameters, *, complete_through: date | None
) -> list[MarketTrendPointRead]:
    points = project_market_trends([bar.close for bar in bars], parameters)
    labels = annotate_moving_average_patterns(
        bars, points, market_chart_settings(parameters), complete_through=complete_through
    )
    return [
        point.model_copy(update={
            "ma_patterns": tuple(MovingAveragePatternRead.model_validate(mark) for mark in marks)
        }) if marks is not None else point
        for point, marks in zip(points, labels, strict=True)
    ]


def project_trend_stage_tags(
    bars: Sequence[ChartBar], *, complete_through: date | None
) -> list[tuple[TrendStageMarkRead, ...] | None]:
    return [
        tuple(
            TrendStageMarkRead(
                label=_TREND_RULES[mark.code].label,
                scope=_TREND_RULES[mark.code].scope,
                **asdict(mark),
            )
            for mark in tags
        )
        if tags is not None else None
        for tags in identify_trend_stages(bars, complete_through=complete_through)
    ]


def project_price_structure(
    bars: Sequence[ChartBar],
    trends: Sequence[MarketTrendPointRead | None],
    patterns: Sequence[tuple[CandlePatternTagRead, ...]],
    *,
    complete_through: date | None,
) -> list[PriceStructurePointRead | None]:
    bullish = {
        bar.trade_date for bar, tags in zip(bars, patterns, strict=True)
        if any(tag.code == "large_bullish" and tag.status == "confirmed" for tag in tags)
    }
    structures = annotate_price_structure(
        bars,
        moving_averages=[point.moving_averages if point else {} for point in trends],
        large_bullish_dates=bullish,
        complete_through=complete_through,
    )
    return [
        PriceStructurePointRead.model_validate(point) if point else None for point in structures
    ]


def project_chart_rows(
    rows: Sequence[Mapping[str, object]],
    *,
    trend: MarketTrendParameters | None = None,
    visible_start: date | None = None,
    visible_end: date | None = None,
    period: ChartBarPeriod = "day",
    complete_through: date | None = None,
) -> list[MarketChartRowRead]:
    """日线排序后调用公共指标计算。重复交易日无法作为唯一的图表观测。"""
    from wealth_quant.features.chart_indicators import close_chart_indicators

    daily: dict[date, dict[str, float | None]] = {}
    for row in rows:
        try:
            trade_date = date.fromisoformat(str(row["trade_date"]))
        except (KeyError, ValueError) as error:
            raise FixedDataCorruptionError("固定日线缺少有效的交易日期。") from error
        if trade_date in daily:
            raise FixedDataCorruptionError("固定日线存在重复交易日期。")
        daily[trade_date] = {field: _number(row.get(field)) for field in _FIELDS}
    if not daily:
        return []
    ordered = sorted(daily.items())

    def calculate() -> list[MarketChartRowRead]:
        bars = [ChartBar(trade_date=day, **values) for day, values in ordered]
        if period != "day":
            bars = aggregate_chart_bars(bars, period)
        closes = [bar.close for bar in bars]
        values = close_chart_indicators(closes)
        turnover = project_turnover_averages(bars)
        volume_price = project_volume_price(bars, complete_through)
        trends = (
            project_chart_trends(bars, trend, complete_through=complete_through)
            if trend else [None] * len(bars)
        )
        patterns = project_candle_pattern_tags(bars, complete_through=complete_through)
        stages = project_trend_stage_tags(bars, complete_through=complete_through)
        structures = project_price_structure(
            bars, trends, patterns, complete_through=complete_through
        )
        rows = []
        for bar, point, averages, market_flow, trend_point, tags, stage, structure in zip(
            bars, values, turnover, volume_price, trends, patterns, stages, structures, strict=True
        ):
            if (visible_start is not None and bar.trade_date < visible_start) or (
                visible_end is not None and bar.trade_date >= visible_end
            ):
                continue
            rows.append(MarketChartRowRead.model_validate({
                "trade_date": bar.trade_date,
                **{field: getattr(bar, field) for field in _FIELDS},
                **asdict(point),
                "turnover_averages": averages,
                "volume_price": market_flow,
                "trend": trend_point,
                "candle_patterns": tags,
                "trend_stages": stage,
                "price_structure": structure,
            }))
        return rows

    return cached_projection(
        "fixed-chart:v1",
        (
            _indicator_source_identity(),
            ordered,
            asdict(trend) if trend else None,
            visible_start,
            visible_end,
            period,
            complete_through,
        ),
        _CHART,
        calculate,
        ttl=86_400 * 7,
    )
