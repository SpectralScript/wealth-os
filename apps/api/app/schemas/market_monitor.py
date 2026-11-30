from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_trend import MarketTrendPointRead

MarketKind = Literal["index", "stock", "fund"]
MarketSeriesStatus = Literal["ok", "delayed", "empty", "unavailable", "unconfigured"]
MarketPriceAdjustment = Literal["raw", "forward_adjusted", "backward_adjusted"]
MarketAdjustmentStatus = Literal["ok", "partial", "missing", "unavailable", "permission"]


class MarketMonitorBar(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    open: float
    high: float
    low: float
    close: float
    previous_close: float | None
    volume: float | None
    amount: float | None = None
    trend: MarketTrendPointRead | None = None


class MarketMonitorSeries(BaseModel):
    symbol: str
    kind: MarketKind
    source: Literal["TuShare", "Wind"]
    status: MarketSeriesStatus
    rows: list[MarketMonitorBar]
    analytics: MarketPriceAnalyticsRead | None = None
    adjustment: MarketPriceAdjustment = "raw"
    adjustment_status: MarketAdjustmentStatus | None = None
    adjustment_anchor: date | None = None
    adjustment_basis: FiniteFloat | None = None


class MarketHistoryPageRead(MarketMonitorSeries):
    next_before: date | None = None


class MarketPriceObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    close: FiniteFloat
    amount: FiniteFloat | None
    latest_return: FiniteFloat | None
    overnight_log_return: FiniteFloat | None
    intraday_log_return: FiniteFloat | None
    analytics: MarketPriceAnalyticsRead
    trend: MarketTrendPointRead
    prior_high5: FiniteFloat | None
    prior_high20: FiniteFloat | None
    distance_to_high5: FiniteFloat | None
    distance_to_high20: FiniteFloat | None
    peak_drawdown60: FiniteFloat | None
    atr20: FiniteFloat | None
    extension_atr20: FiniteFloat | None
    amount_ratio20: FiniteFloat | None
    relative_log_returns: dict[int, FiniteFloat | None]


class MarketResidualObservationRead(BaseModel):
    status: Literal["ok", "missing_industry", "insufficient_history"]
    industry_symbol: str | None = None
    industry_name: str | None = None
    momentum20: FiniteFloat | None = None
    momentum5: FiniteFloat | None = None
    previous_momentum5: FiniteFloat | None = None
    daily_acceleration: FiniteFloat | None = None
    reversal10: FiniteFloat | None = None


class MarketObservationRead(BaseModel):
    source: Literal["TuShare", "Wind"]
    status: MarketSeriesStatus
    benchmark_symbol: str
    benchmark_status: MarketSeriesStatus | None = None
    observation: MarketPriceObservationRead | None = None
    residual: MarketResidualObservationRead | None = None


class MarketBenchmarkRead(BaseModel):
    symbol: str
    name: str
    group: Literal["market", "size", "style"]
    focus: str
    source: Literal["TuShare", "Wind"]
    status: MarketSeriesStatus
    trade_date: date | None
    close: float | None
    previous_close: float | None
    recent_closes: list[float]


class MarketMonitorRead(BaseModel):
    trade_date: date | None
    checked_at: datetime
    items: list[MarketBenchmarkRead]


class EqualWeightPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    close: float
    previous_close: float
    return_ratio: float
    constituents: int
    suspended: int
    trend: MarketTrendPointRead | None = None


class MarketEqualWeightRead(BaseModel):
    start_date: date
    status: Literal["ok", "loading", "incomplete", "unconfigured"]
    pending_date: date | None
    rows: list[EqualWeightPointRead]
    analytics: MarketPriceAnalyticsRead | None = None
