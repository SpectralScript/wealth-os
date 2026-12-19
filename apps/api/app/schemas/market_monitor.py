from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_candle_patterns import CandlePatternTagRead
from app.schemas.market_price_phases import PricePhasePointRead
from app.schemas.market_price_structure import PriceStructurePointRead
from app.schemas.market_trend import MarketTrendPointRead
from app.schemas.market_trend_stages import TrendStageMarkRead
from app.schemas.market_turnover import ChartTurnoverAveragesRead
from app.schemas.market_volume_price import VolumePricePointRead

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
    turnover_averages: ChartTurnoverAveragesRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    volume_price: VolumePricePointRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    price_phase: PricePhasePointRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    trend: MarketTrendPointRead | None = None
    candle_patterns: tuple[CandlePatternTagRead, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    trend_stages: tuple[TrendStageMarkRead, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    price_structure: PriceStructurePointRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class MarketLiveDailyRead(BaseModel):
    trade_date: date
    previous_trade_date: date | None = None
    method: Literal["futu_minutes", "futu_current_daily", "futu_daily"]
    source_id: str
    source_revision: int
    observed_at: datetime
    market_open: bool
    raw_bar: MarketMonitorBar
    delayed: bool = False
    estimated_adjustment: bool = False
    raw_only: bool = False


class MarketLivePeriodRead(BaseModel):
    trade_date: date
    period: Literal["week", "month", "quarter", "year"]
    source_id: str
    source_revision: int
    observed_at: datetime
    market_open: bool
    delayed: bool = False


class MarketVolumeForecastRead(BaseModel):
    trade_date: date
    observed_at: datetime
    closes_at: datetime
    estimated_close_volume: FiniteFloat
    expected_progress: FiniteFloat
    sampled_dates: tuple[date, ...]


ComparisonIndex = Literal["000001.SH", "000300.SH", "000852.SH", "000688.SH", "399006.SZ"]


class IndexComparisonRead(BaseModel):
    symbol: ComparisonIndex
    source: Literal["TuShare"]
    status: MarketSeriesStatus
    used_previous_close: bool
    values: dict[str, FiniteFloat]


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
    adjustment_pending_on: date | None = Field(default=None, exclude_if=lambda value: value is None)
    live_daily: MarketLiveDailyRead | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    live_period: MarketLivePeriodRead | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    volume_forecast: MarketVolumeForecastRead | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    latest_daily: MarketMonitorBar | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    live_refresh_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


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


MarketBenchmarkGroup = Literal["market", "size", "style", "exchange"]


class MarketBenchmarkRead(BaseModel):
    symbol: str
    name: str
    group: MarketBenchmarkGroup
    focus: str
    publisher_type: Literal["exchange_or_index_provider", "third_party"] | None = None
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
