"""个股残差反转的冻结方案、事件依据及研究回读。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.leading_momentum import (
    Code,
    LeadingSnapshotInput,
    LeadingStockDayInput,
    LeadingStockInput,
    ResidualModelRead,
    StockCode,
)
from app.domain.strategy_applications import FixedFields

ReversalScope = Literal["E1", "E2"]
ReversalKind = Literal[
    "temporary_operation",
    "one_off_loss",
    "clarified_information",
    "rumor",
    "governance",
    "structural_deterioration",
    "non_information_selloff",
]
Rationale = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]


class ReversalPolicyInput(FixedFields):
    estimation: Annotated[int, Field(ge=30, le=250)] | None = None
    minimum_universe: Annotated[int, Field(ge=3, le=120)] | None = None
    tail_fraction: Annotated[FiniteFloat, Field(gt=0, le=0.25)] | None = None
    sector_floor5: Annotated[FiniteFloat, Field(ge=-0.5, le=0)] | None = None
    sector_floor20: Annotated[FiniteFloat, Field(ge=-0.5, le=0)] | None = None
    confirmation_sessions: Annotated[int, Field(ge=1, le=10)] | None = None
    maximum_impact_sessions: Annotated[int, Field(ge=1, le=60)] | None = None
    convergence_fraction: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    leave_one_out: bool | None = None
    style_count: Literal[0, 1, 2] | None = None
    profile: Literal["legacy", "e_core"] = "legacy"
    minimum_observations: Annotated[int, Field(ge=30, le=250)] | None = None
    minimum_listing_sessions: Annotated[int, Field(ge=1, le=380)] | None = None
    minimum_amount20: Annotated[FiniteFloat, Field(gt=0, le=1e12)] | None = None
    minimum_float_value: Annotated[FiniteFloat, Field(ge=0, le=1e15)] | None = None
    market_floor5: Annotated[FiniteFloat, Field(ge=-0.5, le=0)] | None = None
    maximum_z: Annotated[FiniteFloat, Field(ge=-20, lt=0)] | None = None
    maximum_residual: Annotated[FiniteFloat, Field(ge=-1, lt=0)] | None = None
    minimum_idiosyncratic: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    minimum_recovery: Annotated[FiniteFloat, Field(ge=0, le=1)] | None = None
    maximum_recovery: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    minimum_reward_risk: Annotated[FiniteFloat, Field(gt=0, le=20)] | None = None
    round_trip_cost: Annotated[FiniteFloat, Field(ge=0, le=0.05)] | None = None


class ReversalEventInput(FixedFields):
    event_id: Code
    symbol: StockCode
    occurred_at: AwareDatetime
    known_at: AwareDatetime
    kind: ReversalKind
    verified: bool
    impact_sessions: Annotated[int, Field(ge=0, le=250)] | None
    evidence_id: UUID
    rationale: Rationale


class ReversalStockDayInput(LeadingStockDayInput):
    amount_yuan: Annotated[FiniteFloat, Field(ge=0, le=1e12)] | None = None
    float_market_value: Annotated[FiniteFloat, Field(gt=0, le=1e15)] | None = None
    sell_pressure_locked: bool | None = None


class ReversalStockInput(LeadingStockInput):
    bars: Annotated[tuple[ReversalStockDayInput, ...], Field(max_length=380)]


class ReversalSnapshotInput(LeadingSnapshotInput):
    stocks: Annotated[tuple[ReversalStockInput, ...], Field(min_length=1, max_length=120)]


class ReversalPlan(FixedFields):
    evidence_id: UUID
    scope: ReversalScope
    snapshot: ReversalSnapshotInput
    policy: ReversalPolicyInput = Field(default_factory=ReversalPolicyInput)
    events: Annotated[tuple[ReversalEventInput, ...], Field(max_length=240)] = ()


class ReversalScoreRead(FixedFields):
    window: int
    skip: int
    raw: FiniteFloat
    cumulative_residual: FiniteFloat
    rr: FiniteFloat
    raw_rank: int
    residual_rank: int
    universe: int
    raw_tail: bool
    residual_tail: bool


ReversalPhase = Literal["PH0", "PH1", "PH2", "PH3", "PH4", "PH5"]


class ReversalGeometryRead(FixedFields):
    residual: FiniteFloat
    residual_low: FiniteFloat
    residual_target: FiniteFloat
    recovery: FiniteFloat
    anticipated_upside: FiniteFloat
    reward_risk: FiniteFloat | None
    event_low: FiniteFloat
    stop: FiniteFloat
    atr14: FiniteFloat
    minimum_adjusted: FiniteFloat
    maximum_adjusted: FiniteFloat
    raw_ratio: FiniteFloat | None


class ReversalPhasePointRead(FixedFields):
    day: date
    phase: ReversalPhase
    reason: str


class ReversalPathRead(FixedFields):
    day: date
    stock: FiniteFloat
    expected: FiniteFloat
    residual: FiniteFloat
    recovery: FiniteFloat | None


class ReversalTraceRead(FixedFields):
    phase: ReversalPhase
    shock_id: str | None
    z10: FiniteFloat | None
    percentile10: FiniteFloat | None
    idiosyncratic_ratio: FiniteFloat | None
    event_grade: str
    event_tag: str | None
    listing_sessions: int | None
    amount20: FiniteFloat | None
    market_return5: FiniteFloat | None
    residual5: FiniteFloat | None
    residual20: FiniteFloat | None
    geometry: ReversalGeometryRead | None
    timeline: tuple[ReversalPhasePointRead, ...]
    path: tuple[ReversalPathRead, ...]


class ReversalSignalRead(FixedFields):
    variant: str
    at: AwareDatetime
    earliest_open: AwareDatetime | None
    event_id: str | None
    event_evidence_id: UUID | None
    event_known_at: AwareDatetime | None
    geometry: ReversalGeometryRead | None = None
    shock_id: str | None = None


class ReversalStockRead(FixedFields):
    symbol: str
    name: str
    sector: str
    scores: dict[str, ReversalScoreRead]
    model: ResidualModelRead | None
    gates: dict[str, bool | None]
    close: FiniteFloat | None
    previous_high3: FiniteFloat | None
    residual_today: FiniteFloat | None
    residual_previous: FiniteFloat | None
    sector_return5: FiniteFloat | None
    sector_return20: FiniteFloat | None
    event_id: str | None
    state: Literal["candidate", "pending", "blocked", "insufficient", "no_signal", "expired"]
    signals: tuple[ReversalSignalRead, ...]
    decisions: dict[str, bool | None]
    trace: ReversalTraceRead | None = None


class ReversalAssessmentRead(FixedFields):
    engine_version: str
    scope: ReversalScope
    formed_on: date
    as_of: AwareDatetime
    benchmark: str
    stocks: tuple[ReversalStockRead, ...]
    holding_windows: tuple[int, ...]


class FrozenReversalStudy(FixedFields):
    plan: ReversalPlan
    result: ReversalAssessmentRead


class ReversalRadarStock(FixedFields):
    symbol: StockCode
    name: str
    phase: ReversalPhase
    z10: FiniteFloat
    recovery: FiniteFloat | None
    event_grade: str
    event_tag: str | None
    state: str


class ReversalReview(FixedFields):
    formed_on: date
    scope: ReversalScope
    evidence_id: UUID
    verified_event_evidence: tuple[UUID, ...]
    state: Literal["cash", "observe", "research", "source_unavailable"]
    candidate_count: int
    model_count: int
    radar_stocks: tuple[ReversalRadarStock, ...] = ()


class ReversalStudyDetail(FrozenReversalStudy):
    review: ReversalReview


class ReversalRadarItem(ReversalRadarStock):
    project_id: UUID
    version_id: UUID
    observed_on: date


class ReversalRadar(FixedFields):
    items: tuple[ReversalRadarItem, ...]
    truncated: bool
