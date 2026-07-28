from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.order import TradeRead
from app.schemas.portfolio import PortfolioRead


class DailyReviewCreate(BaseModel):
    portfolio_id: str
    review_date: date
    market_summary: str | None = None
    discipline_score: int | None = Field(default=None, ge=1, le=5)
    mood_score: int | None = Field(default=None, ge=1, le=5)
    key_decisions: list[str] | None = None
    action_items: list[str] | None = None


class DailyReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    review_date: date
    market_summary: str | None
    discipline_score: int | None
    mood_score: int | None
    key_decisions: list[str]
    action_items: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TradeReviewCreate(BaseModel):
    trade_id: str
    review_date: date
    thesis: str | None = None
    execution_notes: str | None = None
    outcome: str
    lessons: list[str] | None = None


class TradeReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    trade_id: str
    review_date: date
    thesis: str | None
    execution_notes: str | None
    outcome: str
    lessons: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MistakeReviewCreate(BaseModel):
    portfolio_id: str
    trade_review_id: str | None = None
    mistake_type: str
    severity: str
    description: str
    root_cause: str | None = None
    prevention: str | None = None
    occurred_on: date


class MistakeReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    trade_review_id: str | None
    mistake_type: str
    severity: str
    description: str
    root_cause: str | None
    prevention: str | None
    occurred_on: date
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ReviewOverviewRead(BaseModel):
    portfolio_id: str
    start: date
    end: date
    daily_review_count: int
    trade_count: int
    trade_review_count: int
    mistake_count: int
    open_action_item_count: int
    latest_performance_date: date | None
    latest_return_rate: Decimal
    total_return_rate: Decimal
    total_realized_pnl: Decimal
    total_unrealized_pnl: Decimal
    total_fee: Decimal
    net_pnl: Decimal


class MonthlyReviewGenerate(BaseModel):
    portfolio_id: str
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class MonthlyReviewRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    year: int
    month: int
    summary: str | None
    performance_summary: dict[str, object]
    attribution_summary: dict[str, object]
    mistake_summary: dict[str, object]
    action_items: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PerformanceDailyRead(BaseModel):
    id: str
    portfolio_id: str
    performance_date: date
    attribution_type: str
    status: str
    model_version: str
    input_hash: str
    dataset_snapshot_id: str | None
    dataset_release_id: str | None
    dataset_read_mode: str
    dataset_query_summary: dict[str, object]
    generation: int
    beginning_equity: Decimal
    ending_equity: Decimal
    cash_flow: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    fee: Decimal
    return_rate: Decimal
    attribution: dict[str, object]
    data_lineage: dict[str, object]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PerformanceDailyRebuild(BaseModel):
    portfolio_id: str
    performance_date: date
    dataset_snapshot_id: str | None = None


class LedgerSnapshotCapture(BaseModel):
    portfolio_id: str
    snapshot_date: date


class LedgerSnapshotRead(BaseModel):
    id: str
    portfolio_id: str
    snapshot_date: date
    status: str
    model_version: str
    input_hash: str
    generation: int
    base_currency: str
    account_count: int
    position_count: int
    lot_count: int
    fx_rate_count: int
    data_lineage: dict[str, object]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PerformanceAnalyticsPoint(BaseModel):
    performance_date: date
    ending_equity: Decimal
    cash_flow: Decimal
    net_pnl: Decimal
    daily_return: Decimal
    cumulative_return: Decimal
    drawdown: Decimal
    benchmark_close: Decimal | None
    benchmark_daily_return: Decimal | None
    benchmark_cumulative_return: Decimal | None
    excess_cumulative_return: Decimal | None


class PerformanceMonthlyReturn(BaseModel):
    year: int
    month: int
    observation_count: int
    return_rate: Decimal
    net_pnl: Decimal
    cash_flow: Decimal


class PerformanceDimensionAttribution(BaseModel):
    key: str
    net_pnl: Decimal
    fee: Decimal
    gross_pnl: Decimal
    gross_pnl_share: Decimal | None
    observation_count: int
    instrument_count: int


class PerformanceFactorModelRelease(BaseModel):
    id: str
    model_code: str
    name: str
    version: str
    known_at: datetime
    source_hash: str
    factor_return_model_version: str | None
    industry_control_status: str
    categorical_control_statuses: dict[str, Any]
    used: bool


class PerformanceFactorContribution(BaseModel):
    code: str
    name: str
    return_contribution: Decimal
    activity_share: Decimal | None
    observation_count: int


class PerformanceCategoricalControlContribution(PerformanceFactorContribution):
    control_code: str
    control_name: str
    category_code: str
    category_name: str


class PerformanceFactorDailyPoint(BaseModel):
    performance_date: date
    status: str
    release_id: str | None
    release_model_code: str | None
    total_return: Decimal
    factor_return_contribution: Decimal
    industry_return_contribution: Decimal
    categorical_control_return_contribution: Decimal
    intercept_return_contribution: Decimal
    residual_return_contribution: Decimal
    instrument_coverage_ratio: Decimal


class PerformanceFactorAttribution(BaseModel):
    status: str
    findings: list[str]
    model_version: str
    attribution_mode: str
    methodology: str
    observation_count: int
    configured_observation_count: int
    covered_observation_count: int
    uncovered_observation_count: int
    coverage_ratio: Decimal
    average_instrument_coverage_ratio: Decimal | None
    model_releases: list[PerformanceFactorModelRelease]
    factor_contributions: list[PerformanceFactorContribution]
    industry_contributions: list[PerformanceFactorContribution]
    categorical_control_contributions: list[PerformanceCategoricalControlContribution]
    intercept_contribution: Decimal | None
    residual_contribution: Decimal | None
    total_linked_return: Decimal | None
    reconciliation_difference: Decimal | None
    daily_points: list[PerformanceFactorDailyPoint]


class PerformanceXirrCashFlow(BaseModel):
    event_type: str
    occurred_at: datetime
    amount_base: Decimal
    movement_id: str | None
    movement_type: str | None
    currency: str
    original_amount: Decimal | None
    timing_source: str
    fx_rate: Decimal
    fx_rate_record_id: str | None


class PerformanceXirrAnalysis(BaseModel):
    status: str
    findings: list[str]
    model_version: str
    annualized_return: Decimal | None
    root_count: int
    start_at: datetime | None
    end_at: datetime | None
    period_days: Decimal
    external_cash_flow_count: int
    precise_time_count: int
    assumed_time_count: int
    closing_fx_estimate_count: int
    timing_coverage_ratio: Decimal | None
    cash_flows: list[PerformanceXirrCashFlow]


class PerformanceBrinsonIndustryContribution(BaseModel):
    industry: str
    allocation_effect: Decimal
    selection_effect: Decimal
    interaction_effect: Decimal
    total_effect: Decimal
    observation_count: int


class PerformanceBrinsonDailyPoint(BaseModel):
    performance_date: date
    status: str
    composition_date: date | None
    portfolio_return: Decimal
    benchmark_return: Decimal | None
    active_return: Decimal | None
    allocation_effect: Decimal
    selection_effect: Decimal
    interaction_effect: Decimal
    residual_effect: Decimal
    portfolio_weight_coverage: Decimal
    benchmark_weight_coverage: Decimal
    industries: dict[str, dict[str, Decimal]]


class PerformanceBrinsonAttribution(BaseModel):
    status: str
    findings: list[str]
    model_version: str
    methodology: str
    classification_scheme: str
    benchmark_symbol: str | None
    observation_count: int
    covered_observation_count: int
    coverage_ratio: Decimal
    portfolio_return: Decimal | None
    benchmark_return: Decimal | None
    active_return: Decimal | None
    allocation_effect: Decimal | None
    selection_effect: Decimal | None
    interaction_effect: Decimal | None
    residual_effect: Decimal | None
    reconciliation_difference: Decimal | None
    industry_contributions: list[PerformanceBrinsonIndustryContribution]
    daily_points: list[PerformanceBrinsonDailyPoint]
    data_lineage: dict[str, object]


class PerformanceAnalyticsRead(BaseModel):
    portfolio_id: str
    start: date
    end: date
    status: str
    findings: list[str]
    model_version: str
    observation_count: int
    excluded_observation_count: int
    twr_return: Decimal
    annualized_return: Decimal | None
    annualized_volatility: Decimal | None
    maximum_drawdown: Decimal
    current_drawdown: Decimal
    drawdown_peak_date: date | None
    drawdown_trough_date: date | None
    drawdown_recovery_date: date | None
    drawdown_recovery_days: int | None
    current_drawdown_duration_days: int
    money_weighted_return: Decimal | None
    money_weighted_method: str
    net_external_cash_flow: Decimal
    xirr: PerformanceXirrAnalysis
    best_day_return: Decimal | None
    worst_day_return: Decimal | None
    positive_day_ratio: Decimal | None
    top_5_positive_return_concentration: Decimal | None
    benchmark_policy_id: str | None
    benchmark_policy_version: int | None
    benchmark_instrument_id: str | None
    benchmark_market: str | None
    benchmark_symbol: str | None
    benchmark_return: Decimal | None
    excess_return: Decimal | None
    tracking_error: Decimal | None
    information_ratio: Decimal | None
    benchmark_observation_count: int
    monthly_returns: list[PerformanceMonthlyReturn]
    market_attribution: list[PerformanceDimensionAttribution]
    industry_attribution: list[PerformanceDimensionAttribution]
    currency_attribution: list[PerformanceDimensionAttribution]
    brinson_attribution: PerformanceBrinsonAttribution
    factor_attribution: PerformanceFactorAttribution
    points: list[PerformanceAnalyticsPoint]


class ReviewWorkspaceOverviewRead(BaseModel):
    projection_version: Literal["v1"] = "v1"
    cache_key: str
    as_of: datetime
    workspace: Literal["overview", "journal", "trades", "performance"]
    findings: list[str] = Field(default_factory=list)
    selected_portfolio_id: str | None = None
    portfolios: list[PortfolioRead] = Field(default_factory=list)
    overview: ReviewOverviewRead | None = None
    daily_reviews: list[DailyReviewRead] = Field(default_factory=list)
    trades: list[TradeRead] = Field(default_factory=list)
    trade_reviews: list[TradeReviewRead] = Field(default_factory=list)
    mistake_reviews: list[MistakeReviewRead] = Field(default_factory=list)
    performance_items: list[PerformanceDailyRead] = Field(default_factory=list)
    monthly_reviews: list[MonthlyReviewRead] = Field(default_factory=list)
    performance_analytics: PerformanceAnalyticsRead | None = None
    ledger_snapshots: list[LedgerSnapshotRead] = Field(default_factory=list)
