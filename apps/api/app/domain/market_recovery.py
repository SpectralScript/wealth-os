"""市场及行业超跌修复的固定输入、阶段和来源复核。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.strategy_applications import FixedFields

RecoveryScope = Literal["D1", "D2"]
RecoveryPhase = Literal["PH0", "PH1", "PH2", "PH3"]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
StockCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ|BJ)$")]
ETFCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ)$")]
Price = Annotated[FiniteFloat, Field(gt=0, le=1_000_000)]
Ratio = Annotated[FiniteFloat, Field(ge=0, le=1)]
Threshold = Annotated[FiniteFloat, Field(gt=0, le=1)]
Count = Annotated[int, Field(strict=True, ge=0, le=20_000)]


class RecoveryPolicyInput(FixedFields):
    percentile_sessions: Annotated[int, Field(ge=30, le=500)] | None = None
    drawdown_percentile: Threshold | None = None
    minimum_coverage: Threshold | None = None
    breadth_improvement: Threshold | None = None
    advance_floor: Threshold | None = None
    failure_breadth: Threshold | None = None
    confirmation_window: Annotated[int, Field(ge=3, le=30)] | None = None
    reset_sessions: Annotated[int, Field(ge=1, le=10)] | None = None


class RecoveryCountsRead(FixedFields):
    members: Annotated[int, Field(strict=True, gt=0, le=20_000)]
    breadth_eligible: Count
    above_ma20: Count
    low_eligible: Count
    new_low20: Count
    advance_eligible: Count
    advancing: Count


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
    calendar: Annotated[tuple[date, ...], Field(min_length=1, max_length=1_320)]
    bars: Annotated[tuple[RecoveryBarInput, ...], Field(min_length=1, max_length=1_260)]
    products: Annotated[tuple[RecoveryInstrumentInput, ...], Field(max_length=100)]
    constituents: Annotated[tuple[RecoveryConstituentsInput, ...], Field(max_length=420)] = ()


class RecoveryPlan(FixedFields):
    evidence_id: UUID
    snapshot: RecoverySnapshotInput
    policy: RecoveryPolicyInput = Field(default_factory=RecoveryPolicyInput)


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


class RecoverySignalRead(FixedFields):
    variant: str
    formed_at: AwareDatetime
    earliest_open: AwareDatetime | None
    symbol: ETFCode | None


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


class RecoveryStudyDetail(FrozenRecoveryStudy):
    review: RecoveryReview
