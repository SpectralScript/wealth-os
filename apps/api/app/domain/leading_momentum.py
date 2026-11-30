"""主线龙头研究的时点输入与项目回读契约。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.strategy_applications import FixedFields

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
StockCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ|BJ)$")]
TrendShape = Literal["C1", "C2", "C3"]
Regime = Literal["M0", "M1", "M2", "M3", "M4", "M5", "M6"]
Positive = Annotated[FiniteFloat, Field(gt=0, le=1e9)]


class LeadingPolicyInput(FixedFields):
    estimation: Annotated[int, Field(ge=30, le=252)] | None = None
    formation: Annotated[int, Field(ge=5, le=60)] | None = None
    breadth_floor: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    extension_limit: Annotated[FiniteFloat, Field(gt=0, le=20)] | None = None
    confirmation_sessions: Literal[0, 2, 3] | None = None
    pullback_sessions: Annotated[int, Field(ge=3, le=20)] | None = None
    leave_one_out: bool | None = None
    style_count: Literal[0, 1, 2] | None = None
    profile: Literal["legacy", "c_core"] | None = None
    breakout_sessions: Annotated[int, Field(ge=10, le=60)] | None = None
    industry_top: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    stock_top: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    persistence_floor: Annotated[int, Field(ge=1, le=5)] | None = None
    feedback_sessions: Literal[2, 3, 5] | None = None
    trailing_atr: Annotated[FiniteFloat, Field(ge=1, le=10)] | None = None


class LeadingMarketInput(FixedFields):
    day: date
    known_at: AwareDatetime
    close: Positive | None
    regime: Regime | None = None
    risk_veto: bool | None = None
    styles: Annotated[tuple[FiniteFloat | None, ...], Field(max_length=2)] = ()


class LeadingSectorDayInput(FixedFields):
    day: date
    known_at: AwareDatetime
    close: Positive | None
    breadth20: Annotated[FiniteFloat, Field(ge=0, le=1)] | None = None


class LeadingStockDayInput(FixedFields):
    day: date
    known_at: AwareDatetime
    high: Positive | None
    low: Positive | None
    close: Positive | None
    eligible: bool | None = None
    negative_event: bool | None = None
    leave_one_out_close: Positive | None = None
    raw_close: Positive | None = None
    crowded: bool | None = None


class LeadingSectorInput(FixedFields):
    code: Code
    name: Name
    index: Code
    known_at: AwareDatetime
    effective_on: date
    bars: Annotated[tuple[LeadingSectorDayInput, ...], Field(max_length=380)]
    effective_until: date | None = None


class LeadingStockInput(FixedFields):
    symbol: StockCode
    name: Name
    sector: Code
    known_at: AwareDatetime
    effective_on: date
    bars: Annotated[tuple[LeadingStockDayInput, ...], Field(max_length=380)]
    effective_until: date | None = None
    listed_on: date | None = None


class LeadingSnapshotInput(FixedFields):
    formed_on: date
    as_of: AwareDatetime
    calendar: Annotated[tuple[date, ...], Field(min_length=1, max_length=410)]
    benchmark: Code
    market: Annotated[tuple[LeadingMarketInput, ...], Field(max_length=380)]
    sectors: Annotated[tuple[LeadingSectorInput, ...], Field(min_length=1, max_length=50)]
    stocks: Annotated[tuple[LeadingStockInput, ...], Field(min_length=1, max_length=120)]


class LeadingPlan(FixedFields):
    evidence_id: UUID
    primary_shape: TrendShape
    snapshot: LeadingSnapshotInput
    policy: LeadingPolicyInput = Field(default_factory=LeadingPolicyInput)


class ResidualModelRead(FixedFields):
    intercept: FiniteFloat
    market_beta: FiniteFloat
    industry_beta: FiniteFloat
    style_betas: tuple[FiniteFloat, ...]
    residual_sigma: FiniteFloat
    observations: int
    residual_lag1: FiniteFloat | None
    beta_split_change: FiniteFloat | None
    industry_intercept: FiniteFloat | None = None
    industry_market_beta: FiniteFloat | None = None


class ResidualMomentumRead(FixedFields):
    model: ResidualModelRead
    raw: FiniteFloat
    cumulative_residual: FiniteFloat
    rm: FiniteFloat
    rm5: FiniteFloat
    previous_rm5: FiniteFloat | None
    rm3: FiniteFloat | None = None
    rm10: FiniteFloat | None = None
    positive_ratio: FiniteFloat | None = None
    daily_acceleration: FiniteFloat | None = None


class LeadingSectorRead(FixedFields):
    code: str
    name: str
    index: str
    rs20: FiniteFloat | None
    absolute20: FiniteFloat | None
    slope20: FiniteFloat | None
    slope60: FiniteFloat | None
    breadth20: FiniteFloat | None
    rank: int | None
    leader: bool | None
    acceleration: FiniteFloat | None
    persistence5: int | None = None
    breadth_change5: FiniteFloat | None = None
    rs5: FiniteFloat | None = None
    rs10: FiniteFloat | None = None
    rs60: FiniteFloat | None = None
    cohort_size: int | None = None
    rank_fraction: FiniteFloat | None = None
    phase: Literal["early", "confirmed", "expanding", "climax", "fading"] | None = None


class LeadingShapeRead(FixedFields):
    shape: TrendShape
    state: Literal["candidate", "pending", "no_signal", "insufficient"]
    blockers: tuple[str, ...]
    origin: date | None
    signal_at: AwareDatetime | None
    next_open_at: AwareDatetime | None
    trigger_level: FiniteFloat | None = None
    entry_low: FiniteFloat | None = None
    entry_high: FiniteFloat | None = None


class LeadingAttributionPointRead(FixedFields):
    day: date
    total: FiniteFloat
    market: FiniteFloat
    industry: FiniteFloat
    other: FiniteFloat
    residual: FiniteFloat


class LeadingStockRead(FixedFields):
    symbol: str
    name: str
    sector: str
    close: FiniteFloat | None
    prior_high: FiniteFloat | None
    slope20: FiniteFloat | None
    slope60: FiniteFloat | None
    acceleration: FiniteFloat | None
    atr20: FiniteFloat | None
    extension: FiniteFloat | None
    extension_band: Literal["low", "middle", "high", "extreme"] | None
    residual: ResidualMomentumRead | None
    rm_rank: int | None
    raw_rank: int | None
    comparisons: tuple[str, ...]
    shapes: tuple[LeadingShapeRead, ...]
    listing_sessions: int | None = None
    peer_count: int | None = None
    rm_fraction: FiniteFloat | None = None
    rm60: FiniteFloat | None = None
    fit_start: date | None = None
    fit_end: date | None = None
    trend_quality: FiniteFloat | None = None
    trend_efficiency: FiniteFloat | None = None
    attribution: tuple[LeadingAttributionPointRead, ...] = ()


class LeadingAssessmentRead(FixedFields):
    engine_version: str
    formed_on: date
    as_of: AwareDatetime
    benchmark: str
    market_state: Regime | None
    market_veto: bool | None
    sectors: tuple[LeadingSectorRead, ...]
    stocks: tuple[LeadingStockRead, ...]
    holding_windows: tuple[int, ...]
    feedback_windows: tuple[int, ...]


class FrozenLeadingStudy(FixedFields):
    plan: LeadingPlan
    result: LeadingAssessmentRead


class LeadingReview(FixedFields):
    formed_on: date
    shape: TrendShape
    evidence_id: UUID
    state: Literal["research", "observe", "cash", "source_unavailable"]
    candidate_count: int
    model_count: int
    profile: Literal["legacy", "c_core"] | None = None


class LeadingStudyDetail(FrozenLeadingStudy):
    review: LeadingReview
