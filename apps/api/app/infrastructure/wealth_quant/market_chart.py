"""将标准日行情和 WealthQuant 指标投影到同一日期轴。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import TypeAdapter

from app.application.fixed_data import FixedDataCorruptionError
from app.infrastructure.wealth_quant.market_cache import cached_projection
from app.infrastructure.wealth_quant.source import digest
from app.schemas.fixed_data import MarketChartRowRead
from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_trend import MarketTrendParameters, MarketTrendPointRead

if TYPE_CHECKING:
    from wealth_quant.features.chart_indicators import TrendChartSettings

_FIELDS = ("open", "high", "low", "close", "volume", "amount")
_TRENDS = TypeAdapter(list[MarketTrendPointRead])
_ANALYTICS = TypeAdapter(MarketPriceAnalyticsRead)
_CHART = TypeAdapter(list[MarketChartRowRead])


@lru_cache(maxsize=1)
def _indicator_source_identity() -> tuple[str, ...]:
    from wealth_quant.features import chart_indicators
    from wealth_quant.features.computation import technical_indicators

    return tuple(
        digest(Path(path))
        for path in (__file__, chart_indicators.__file__, technical_indicators.__file__)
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


def project_chart_rows(
    rows: Sequence[Mapping[str, object]],
    *,
    trend: MarketTrendParameters | None = None,
    visible_start: date | None = None,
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
        closes = [bar["close"] for _, bar in ordered]
        values = close_chart_indicators(closes)
        trends = project_market_trends(closes, trend) if trend else [None] * len(closes)
        return [
            MarketChartRowRead.model_validate(
                {"trade_date": day, **bar, **asdict(point), "trend": trend_point}
            )
            for (day, bar), point, trend_point in zip(ordered, values, trends, strict=True)
            if visible_start is None or day >= visible_start
        ]

    return cached_projection(
        "fixed-chart:v1",
        (_indicator_source_identity(), ordered, asdict(trend) if trend else None, visible_start),
        _CHART,
        calculate,
        ttl=86_400 * 7,
    )
