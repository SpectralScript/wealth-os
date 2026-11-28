"""个股残差反转的冻结方案、事件依据及研究回读。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.leading_momentum import Code, LeadingSnapshotInput, ResidualModelRead, StockCode
from app.domain.strategy_applications import FixedFields

ReversalScope = Literal["E1", "E2"]
ReversalKind = Literal[
    "temporary_operation",
    "one_off_loss",
    "clarified_information",
    "rumor",
    "governance",
    "structural_deterioration",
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


class ReversalPlan(FixedFields):
    evidence_id: UUID
    scope: ReversalScope
    snapshot: LeadingSnapshotInput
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


class ReversalSignalRead(FixedFields):
    variant: str
    at: AwareDatetime
    earliest_open: AwareDatetime | None
    event_id: str | None
    event_evidence_id: UUID | None
    event_known_at: AwareDatetime | None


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


class ReversalReview(FixedFields):
    formed_on: date
    scope: ReversalScope
    evidence_id: UUID
    verified_event_evidence: tuple[UUID, ...]
    state: Literal["cash", "observe", "research", "source_unavailable"]
    candidate_count: int
    model_count: int


class ReversalStudyDetail(FrozenReversalStudy):
    review: ReversalReview
