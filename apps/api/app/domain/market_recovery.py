"""市场及行业超跌修复的固定输入、阶段和来源复核。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.strategy_applications import FixedFields

RecoveryScope = Literal["D1", "D2"]
RecoveryPhase = Literal["PH0", "PH1", "PH2", "PH3"]
RecoveryTimelinePhase = Literal["PH0", "PH1", "PH2", "PH3", "FAIL", "END"]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
StockCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ|BJ)$")]
ETFCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ)$")]
Price = Annotated[FiniteFloat, Field(gt=0, le=1_000_000)]
Ratio = Annotated[FiniteFloat, Field(ge=0, le=1)]
Threshold = Annotated[FiniteFloat, Field(gt=0, le=1)]
Count = Annotated[int, Field(strict=True, ge=0, le=20_000)]


class RecoveryPolicyInput(FixedFields):
    percentile_sessions: Annotated[int, Field(ge=30, le=1260)] | None = None
    drawdown_percentile: Threshold | None = None
    minimum_coverage: Threshold | None = None
    breadth_improvement: Threshold | None = None
    advance_floor: Threshold | None = None
    failure_breadth: Threshold | None = None
    confirmation_window: Annotated[int, Field(ge=3, le=30)] | None = None
    reset_sessions: Annotated[int, Field(ge=1, le=10)] | None = None
    profile: Literal["legacy", "d_core", "d_state"] = "legacy"
    minimum_reward_risk: Annotated[FiniteFloat, Field(gt=0, le=20)] | None = None
    minimum_etf_amount20: Annotated[FiniteFloat, Field(gt=0, le=1e12)] | None = None


class RecoveryCountsRead(FixedFields):
    members: Annotated[int, Field(strict=True, gt=0, le=20_000)]
    breadth_eligible: Count
    above_ma20: Count
    low_eligible: Count
    new_low20: Count
    advance_eligible: Count
    advancing: Count


class RecoveryMarketInput(FixedFields):
    close: Price | None = None
    breadth20: Ratio | None = None
    coverage: Ratio | None = None


class RecoveryProductInput(FixedFields):
    symbol: ETFCode
    close: Price
    tradable: bool
    quality_passed: bool | None = None
    amount20: Annotated[FiniteFloat, Field(gt=0, le=1e12)] | None = None


class RecoveryBarInput(FixedFields):
    day: date
    known_at: AwareDatetime
    close: Price | None
    high: Price | None
    low: Price | None
    systemic_veto: bool | None = None
    local_veto: bool | None = None
    review_passed: bool | None = None
    limit_down_ratio: Ratio | None = None
    counts: RecoveryCountsRead | None = None
    market: RecoveryMarketInput | None = None
    open: Price | None = None
    etfs: Annotated[tuple[RecoveryProductInput, ...], Field(max_length=100)] = ()


class RecoveryConstituentsInput(FixedFields):
    day: date
    known_at: AwareDatetime
    members: Annotated[tuple[StockCode, ...], Field(min_length=1, max_length=8_000)]
    closes: Annotated[dict[StockCode, Price], Field(max_length=8_000)]


class RecoveryInstrumentInput(FixedFields):
    symbol: ETFCode
    name: Name
    index: Code
    kind: Literal["broad_equity", "sector_equity", "other"]
    known_at: AwareDatetime
    listed_on: date
    tracking_from: date
    delisted_on: date | None = None
    tracking_until: date | None = None
    priority: Annotated[int, Field(ge=0, le=1_000)] = 0


class RecoverySnapshotInput(FixedFields):
    scope: RecoveryScope
    index: Code
    name: Name
    observed_on: date
    as_of: AwareDatetime
    calendar: Annotated[tuple[date, ...], Field(min_length=1, max_length=1_550)]
    bars: Annotated[tuple[RecoveryBarInput, ...], Field(min_length=1, max_length=1_430)]
    products: Annotated[tuple[RecoveryInstrumentInput, ...], Field(max_length=100)]
    constituents: Annotated[tuple[RecoveryConstituentsInput, ...], Field(max_length=420)] = ()


class RecoveryPlan(FixedFields):
    evidence_id: UUID
    snapshot: RecoverySnapshotInput
    policy: RecoveryPolicyInput = Field(default_factory=RecoveryPolicyInput)


class RecoveryOversoldEvidenceRead(FixedFields):
    history_sessions: int
    drawdown_samples: int
    return_samples: int
    drawdown_limit: Ratio
    return_limit: Ratio
    breadth_limit: Ratio
    residual_limit: Ratio | None
    drawdown_met: bool | None
    return_met: bool | None
    breadth_met: bool | None
    residual_met: bool | None
    drawdown_band: Literal["extreme", "oversold", "moderate", "normal"] | None
    z10_band: Literal["extreme", "significant", "ordinary", "below_threshold"] | None


class RecoveryExhaustionEvidenceRead(FixedFields):
    decline_threshold: Ratio
    minimum_stable_sessions: int
    observation_limit: int
    decline_ratio: FiniteFloat | None
    mean_ceiling: Ratio | None
    decline_met: bool | None
    down_day_amount: FiniteFloat | None
    declining_amount_share: Ratio | None
    amplitude: FiniteFloat | None
    event_origin: date | None = None
    event_session: int | None = None
    event_low: FiniteFloat | None = None
    event_valid: bool = False
    stable_met: bool | None = None
    conditions_met: bool | None = False


class RecoveryGeometryRead(FixedFields):
    peak: FiniteFloat
    low: FiniteFloat
    atr14: FiniteFloat
    stop: FiniteFloat
    target: FiniteFloat
    reward_risk: FiniteFloat | None
    maximum_entry: FiniteFloat
    etf_maximum_entry: FiniteFloat | None
    etf_stop: FiniteFloat | None
    index_per_etf: FiniteFloat | None


class RecoveryConfirmationEvidenceRead(FixedFields):
    breadth_threshold: Ratio
    breadth_before: Ratio | None
    breadth_required: FiniteFloat | None
    breakout_gap: FiniteFloat | None
    minimum_space_ratio: FiniteFloat
    event_origin: date | None = None
    event_peak: FiniteFloat | None = None
    event_low: FiniteFloat | None = None
    geometry: RecoveryGeometryRead | None = None
    etf_symbol: ETFCode | None = None
    next_open: AwareDatetime | None = None
    conditions_met: bool | None = False


class RecoveryDiagnosticsRead(FixedFields):
    signed_drawdown60: FiniteFloat | None
    lower_percentile: Ratio | None
    return10: FiniteFloat | None
    return10_percentile: Ratio | None
    z10: FiniteFloat | None
    market_breadth_change5: FiniteFloat | None
    market_no_new_low: bool | None
    residual10: FiniteFloat | None
    residual_percentile: Ratio | None
    new_low_mean3: Ratio | None
    prior_new_low_mean3_max: Ratio | None
    atr14: FiniteFloat | None
    rolling_peak: FiniteFloat | None
    ma5: FiniteFloat | None
    high: FiniteFloat | None = None
    open: FiniteFloat | None = None
    sessions_without_new_low: int | None = None
    space_ratio: FiniteFloat | None = None
    frozen_residual3: FiniteFloat | None = None
    oversold: RecoveryOversoldEvidenceRead | None = None
    exhaustion: RecoveryExhaustionEvidenceRead | None = None
    confirmation: RecoveryConfirmationEvidenceRead | None = None


class RecoveryMeasurementRead(FixedFields):
    day: date
    cutoff: AwareDatetime
    close: FiniteFloat | None
    low: FiniteFloat | None
    drawdown60: FiniteFloat | None
    percentile: FiniteFloat | None
    breadth20: FiniteFloat | None
    breadth_change5: FiniteFloat | None
    new_low20: FiniteFloat | None
    new_low_change5: FiniteFloat | None
    advance_ratio: FiniteFloat | None
    index_return: FiniteFloat | None
    previous_high5: FiniteFloat | None
    slope60: FiniteFloat | None
    limit_down_ratio: FiniteFloat | None
    limit_down_change5: FiniteFloat | None
    samples: RecoveryCountsRead | None
    systemic_veto: bool | None
    local_veto: bool | None
    review_passed: bool | None
    gates: dict[str, bool | None]
    diagnostics: RecoveryDiagnosticsRead | None = None


class RecoveryPhasePointRead(FixedFields):
    day: date
    phase: RecoveryTimelinePhase
    reason: str


class RecoverySignalRead(FixedFields):
    variant: str
    formed_at: AwareDatetime
    earliest_open: AwareDatetime | None
    symbol: ETFCode | None
    geometry: RecoveryGeometryRead | None = None


class RecoveryFeedbackRead(FixedFields):
    horizon: int
    day: date | None
    index_return: FiniteFloat | None
    breadth_change: FiniteFloat | None
    new_low_change: FiniteFloat | None
    continued: bool | None


class RecoveryEpisodeRead(FixedFields):
    origin: date
    phase: RecoveryPhase
    state: Literal["observing", "confirmed", "continued", "failed", "expired", "completed"]
    exhaustion_on: date | None
    confirmation_on: date | None
    continuation_on: date | None
    repair_low: FiniteFloat | None
    failure_on: date | None
    failure_reasons: tuple[str, ...]
    signals: tuple[RecoverySignalRead, ...]
    feedback: tuple[RecoveryFeedbackRead, ...]
    unavailable_variants: tuple[str, ...]
    timeline: tuple[RecoveryPhasePointRead, ...] = ()
    residual_alpha: FiniteFloat | None = None
    residual_beta: FiniteFloat | None = None
    residual3: FiniteFloat | None = None


class RecoveryAssessmentRead(FixedFields):
    engine_version: str
    scope: RecoveryScope
    index: str
    name: str
    as_of: AwareDatetime
    latest: RecoveryMeasurementRead
    observations: tuple[RecoveryMeasurementRead, ...]
    episodes: tuple[RecoveryEpisodeRead, ...]
    repair_controls: tuple[RecoverySignalRead, ...]
    instruments: tuple[RecoveryInstrumentInput, ...]
    holding_windows: tuple[int, ...]
    feedback_windows: tuple[int, ...]


class FrozenRecoveryStudy(FixedFields):
    plan: RecoveryPlan
    result: RecoveryAssessmentRead


class RecoveryReview(FixedFields):
    observed_on: date
    scope: RecoveryScope
    index: str
    name: str
    evidence_id: UUID
    phase: RecoveryPhase | None
    state: Literal["cash", "observe", "research", "source_unavailable"]
    confirmed_count: int
    engine_version: str | None = None
    signed_drawdown60: FiniteFloat | None = None
    breadth_change5: FiniteFloat | None = None
    residual3: FiniteFloat | None = None
    reward_risk: FiniteFloat | None = None


class RecoveryStudyDetail(FrozenRecoveryStudy):
    review: RecoveryReview


class RecoveryRadarItem(FixedFields):
    project_id: UUID
    version_id: UUID
    review: RecoveryReview


class RecoveryRadar(FixedFields):
    items: tuple[RecoveryRadarItem, ...]
    truncated: bool
