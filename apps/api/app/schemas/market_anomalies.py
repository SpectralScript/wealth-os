from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat, computed_field

from app.infrastructure.wealth_quant.contracts.market import (
    AnomalyCode,
    BoxBreakout,
    BoxBreakoutTiming,
    EarlyUptrendTiming,
    Family,
    Profile,
    ReboundEvidence,
    SpeedBand,
    Trend,
    UptrendForecast,
    UptrendForecastCheck,
    UptrendOutcomeSummary,
    UptrendStage,
    VolumePriceRange,
    WeeklyPullback,
)
from app.schemas.market_equity_snapshot import EquitySnapshotStatus

AnomalyScope = Literal["stock", "market", "industry", "theme", "custom"]
AnomalyScopeFilter = Literal[AnomalyScope, "index"]
BoxBreakoutFilter = Literal["observation", "confirmed"]
UptrendPhaseFilter = Literal["early", "established"]
AnomalySortDirection = Literal["asc", "desc"]
AnomalySort = Literal[
    "symbol", "event", "move", "window", "trend",
    "gain_since_low", "path_efficiency", "daily_rate", "daily_volatility",
    "max_drawdown", "excess_return", "forecast_return", "forecast_probability",
    "box_top", "box_bottom", "clearance", "breakout_volume_ratio",
    "rebound_loss", "rebound_low", "rebound_ma10",
    "rebound_followthrough", "rebound_invalidation",
    "volume_ratio", "volume_shares", "volume_ma5", "volume_ma20", "volume_price_position",
    "volume_return_5d", "volume_gain_from_low_5d", "volume_gain_from_high_5d",
    "volume_pe_ttm", "volume_float_market_cap",
    "volume_dividend_yield_ttm", "volume_turnover_rate",
    "volume_industry", "industry_volume_ratio", "industry_volume_breakout_ratio",
    "volume_industry_level_two", "industry_level_two_volume_ratio",
    "industry_level_two_volume_breakout_ratio",
    "weekly_rising_weeks", "weekly_drawdown", "weekly_efficiency",
    "weekly_support", "weekly_support_distance", "weekly_pullback_depth", "weekly_touch_date",
    "weekly_long_trend_return", "weekly_long_trend_shape",
]


class MarketAnomalyRuleRead(BaseModel):
    code: AnomalyCode
    label: str
    description: str
    family: Family
    profiles: tuple[Profile, ...]
    index_description: str | None = None


class MarketUptrendContextRead(BaseModel):
    low_date: date | None = None
    gain_since_low: FiniteFloat | None = None
    benchmark_return: FiniteFloat | None = None
    excess_return: FiniteFloat | None = None


class MarketVolumeIndustryRead(BaseModel):
    code: str
    name: str
    level: Literal[1, 2] = 1
    volume_ratio: FiniteFloat
    breakout_ratio: FiniteFloat
    breakout_members: int
    analyzed_members: int
    total_members: int


class MarketVolumeIndustryScanRead(BaseModel):
    status: Literal["pending", "below_threshold", "ready"]
    leader: MarketVolumeIndustryRead | None = None
    qualifying_industries: tuple[MarketVolumeIndustryRead, ...] | None = None
    market_volume_ratio: FiniteFloat | None = None
    price_history_unavailable: int = 0


class MarketVolumeStockRead(BaseModel):
    return_5d: FiniteFloat | None = None
    gain_from_low_5d: FiniteFloat | None = None
    gain_from_high_5d: FiniteFloat | None = None
    pe_ttm: FiniteFloat | None = None
    float_market_cap_cny: FiniteFloat | None = None
    dividend_yield_ttm: FiniteFloat | None = None
    turnover_rate: FiniteFloat | None = None


class MarketAnomalyRead(BaseModel):
    symbol: str
    name: str
    scope: AnomalyScope
    target: Literal["stock", "index", "equal-weight", "industry", "theme", "stock-group"]
    code: AnomalyCode
    trend: Trend | None = None
    window: int
    move: FiniteFloat | None = None
    baseline_move: FiniteFloat | None = None
    volatility_multiple: FiniteFloat | None = None
    fit: FiniteFloat | None = None
    distance: FiniteFloat | None = None
    absolute_threshold: FiniteFloat | None = None
    historical_cutoff: FiniteFloat | None = None
    relative_return: FiniteFloat | None = None
    market_return: FiniteFloat | None = None
    market_breadth: FiniteFloat | None = None
    opening_gap: FiniteFloat | None = None
    intraday_excursion: FiniteFloat | None = None
    recovered_fraction: FiniteFloat | None = None
    amount_ratio: FiniteFloat | None = None
    volatility_now: FiniteFloat | None = None
    volatility_reference: FiniteFloat | None = None
    market_beta: FiniteFloat | None = None
    expected_return: FiniteFloat | None = None
    market_residual: FiniteFloat | None = None
    daily_volatility: FiniteFloat | None = None
    constituent_up: FiniteFloat | None = None
    constituent_down: FiniteFloat | None = None
    constituent_sample: int | None = None
    constituent_total: int | None = None
    prior_range: FiniteFloat | None = None
    box_breakout: BoxBreakout | None = None
    box_breakout_band: SpeedBand | None = None
    box_from: date | None = None
    box_to: date | None = None
    breakout_date: date | None = None
    rebound: ReboundEvidence | None = None
    rebound_band: SpeedBand | None = None
    rebound_date: date | None = None
    rebound_low_date: date | None = None
    weekly_pullback: WeeklyPullback | None = None
    weekly_touch_date: date | None = None
    rising_days: int | None = None
    trend_days: int | None = None
    trend_days_is_minimum: bool = False
    uptrend_daily_volatility: FiniteFloat | None = None
    uptrend_recent_daily_volatility: FiniteFloat | None = None
    uptrend_max_drawdown: FiniteFloat | None = None
    uptrend_max_daily_move: FiniteFloat | None = None
    uptrend_top_two_gains_share: FiniteFloat | None = None
    uptrend_aligned_days: int | None = None
    uptrend_close_to_ma20: FiniteFloat | None = None
    uptrend_return_30: FiniteFloat | None = None
    uptrend_top_two_gains_share_30: FiniteFloat | None = None
    uptrend_advancing_blocks: int | None = None
    uptrend_path_efficiency: FiniteFloat | None = None
    uptrend_stage: UptrendStage | None = None
    uptrend_daily_rate: FiniteFloat | None = None
    uptrend_speed_band: SpeedBand | None = None
    uptrend_prior_return_20: FiniteFloat | None = None
    uptrend_prior_return_40: FiniteFloat | None = None
    uptrend_started_on: date | None = None
    uptrend_context: MarketUptrendContextRead | None = None
    ma5_crossed_ma10: bool = False
    ma5_crossed_ma20: bool = False
    volume_shares: FiniteFloat | None = None
    volume_ma5: FiniteFloat | None = None
    volume_ma20: FiniteFloat | None = None
    volume_ratio: FiniteFloat | None = None
    volume_industry: MarketVolumeIndustryRead | None = None
    volume_industry_level_two: MarketVolumeIndustryRead | None = None
    volume_stock: MarketVolumeStockRead | None = None
    volume_price_range: VolumePriceRange | None = None
    forecasts: tuple[UptrendForecast, ...] = ()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def volume_price_is_low(self) -> bool:
        return self.volume_price_range is not None and self.volume_price_range.is_low_position


class MarketAnomalyCoverage(BaseModel):
    eligible: int = 0
    analyzed: int = 0
    pending: int = 0


class MarketAnomaliesRead(BaseModel):
    rule_version: int | None = None
    status: Literal["waiting", "running", "partial", "ready", "unconfigured", "unavailable"]
    trade_date: date | None = None
    updated_at: datetime | None = None
    trading_days: list[date] = Field(default_factory=list)
    coverage: dict[AnomalyScope, MarketAnomalyCoverage] = Field(default_factory=dict)
    limit_days: int = 0
    limit_eligible: int = 0
    limit_analyzed: int = 0
    stock_session_analyzed: int = 0
    stock_amount_analyzed: int = 0
    stock_volatility_analyzed: int = 0
    stock_rounding_analyzed: int = 0
    stock_turn_analyzed: int = 0
    stock_rebound_analyzed: int | None = None
    rebound_rule_version: int | None = None
    stock_box_breakout_analyzed: int | None = None
    stock_uptrend_analyzed: int = 0
    stock_early_uptrend_analyzed: int = 0
    stock_weekly_pullback_analyzed: int | None = None
    weekly_pullback_valuation_status: EquitySnapshotStatus | None = None
    stock_volume_analyzed: int = 0
    volume_industry_scan: MarketVolumeIndustryScanRead | None = None
    opportunities_available: bool = False
    board_benchmark_days: int = 0
    catalog_complete: bool = True
    total: int = 0
    items: list[MarketAnomalyRead] = Field(default_factory=list)
    rules: list[MarketAnomalyRuleRead]
    baseline_rule: str


class MarketUptrendEvaluationSeriesRead(BaseModel):
    archived_sessions: int = 0
    replay: tuple[UptrendOutcomeSummary, ...] = ()
    recorded: tuple[UptrendOutcomeSummary, ...] = ()
    forecasts: tuple[UptrendForecast, ...] = ()
    checks: tuple[UptrendForecastCheck, ...] = ()


class MarketEarlyUptrendEvaluationRead(MarketUptrendEvaluationSeriesRead):
    timing: EarlyUptrendTiming


class MarketSupportEvaluationRead(BaseModel):
    rule_version: int
    archived_sessions: int
    replay: tuple[UptrendOutcomeSummary, ...]
    recorded: tuple[UptrendOutcomeSummary, ...]
    forecasts: tuple[UptrendForecast, ...]
    observation_checks: tuple[UptrendForecastCheck, ...]
    confirmation_checks: tuple[UptrendForecastCheck, ...]
    timing: BoxBreakoutTiming


class MarketBoxBreakoutEvaluationRead(MarketSupportEvaluationRead):
    pass


class MarketReboundEvaluationRead(MarketSupportEvaluationRead):
    recent_window_from: date | None = None
    recent_replay: tuple[UptrendOutcomeSummary, ...] = ()


class MarketUptrendEvaluationRead(MarketUptrendEvaluationSeriesRead):
    status: Literal["waiting", "unconfigured", "ready"]
    rule_version: int
    as_of: date | None = None
    window_from: date | None = None
    history_sessions: int = 0
    available_sessions: int = 0
    early: MarketEarlyUptrendEvaluationRead | None = None
    breakout: MarketBoxBreakoutEvaluationRead | None = None
    rebound: MarketReboundEvaluationRead | None = None
