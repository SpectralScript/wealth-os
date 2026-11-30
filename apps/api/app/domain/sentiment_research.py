"""短线情绪研究的同口径历史、题材来源和研究结果。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.leading_momentum import Code, StockCode
from app.domain.strategy_applications import FixedFields

SentimentScope = Literal["F1", "F2"]
SentimentModule = Literal["F1A", "F1B", "F2A", "F2B"]
SentimentCycleState = Literal["S0", "S1", "S2", "S3", "S4", "S5", "UNKNOWN"]
SentimentPhase = Literal["ice", "repair", "ferment", "climax", "retreat", "mixed"]
EventImpact = Literal["unverified", "short_term", "material_earnings", "falsified", "exhausted"]
EventState = Literal[
    "unverified",
    "awaiting_feedback",
    "observing",
    "spreading",
    "negative_feedback",
    "falsified",
    "exhausted",
    "fundamental_review",
]
Price = Annotated[FiniteFloat, Field(gt=0, le=1e6)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]


class SentimentSegmentInput(FixedFields):
    board: Literal["main", "star", "chinext", "beijing"]
    band: Literal["5", "10", "20", "30"]
    rule_period: Code


class SentimentPolicyInput(FixedFields):
    history: Annotated[int, Field(ge=10, le=120)] | None = None
    min_coverage: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    ice_window: Annotated[int, Field(ge=1, le=10)] | None = None
    min_turnover_yuan: Annotated[FiniteFloat, Field(gt=0, le=1e12)] | None = None
    min_strength: Annotated[FiniteFloat, Field(ge=0, le=0.3)] | None = None
    min_theme_active: Annotated[int, Field(ge=2, le=50)] | None = None
    event_window: Annotated[int, Field(ge=2, le=10)] | None = None
    concentration_high: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    profile: Literal["legacy", "f_core"] = "legacy"
    confirmation_time: Literal["09:45", "10:00", "10:30"] = "10:00"
    submodule: SentimentModule | None = None


class SentimentBarInput(FixedFields):
    symbol: StockCode
    previous: Price
    opening: Price
    high: Price
    low: Price
    close: Price
    upper: Price | None
    lower: Price | None
    turnover_yuan: Annotated[FiniteFloat, Field(ge=0, le=1e12)] | None
    board: Literal["main", "star", "chinext", "beijing"]
    limit_reference: Price | None = None
    risk_veto: bool | None = None


class SentimentDayInput(FixedFields):
    day: date
    known_at: AwareDatetime
    universe: Annotated[int, Field(ge=1, le=8000)]
    suspended: Annotated[int, Field(ge=0, le=8000)]
    systemic_veto: bool | None
    bars: Annotated[tuple[SentimentBarInput, ...], Field(max_length=3500)]
    benchmark_return: FiniteFloat | None = None
    portfolio_veto: bool | None = None


class ThemeLinkInput(FixedFields):
    symbol: StockCode
    theme: Code
    known_at: AwareDatetime
    effective_on: date
    effective_until: date | None = None
    role: Literal["core", "direct", "indirect"] | None = None
    evidence_id: UUID | None = None


class EventScoreInput(FixedFields):
    reliability: Annotated[int, Field(ge=0, le=25, strict=True)]
    novelty: Annotated[int, Field(ge=0, le=20, strict=True)]
    significance: Annotated[int, Field(ge=0, le=20, strict=True)]
    transmission: Annotated[int, Field(ge=0, le=15, strict=True)]
    market_response: Annotated[int, Field(ge=0, le=10, strict=True)]
    remaining_space: Annotated[int, Field(ge=0, le=10, strict=True)]


class ThemeEventInput(FixedFields):
    event_id: Code
    theme: Code
    occurred_at: AwareDatetime
    first_public_at: AwareDatetime
    known_at: AwareDatetime
    impact: EventImpact
    evidence_id: UUID
    rationale: Reason
    score: EventScoreInput | None = None
    cluster_id: Code | None = None


class SentimentSnapshotInput(FixedFields):
    scope: SentimentScope
    segment: SentimentSegmentInput
    formed_on: date
    as_of: AwareDatetime
    calendar: Annotated[tuple[date, ...], Field(min_length=1, max_length=180)]
    observations: Annotated[tuple[SentimentDayInput, ...], Field(min_length=1, max_length=150)]
    themes: Annotated[tuple[ThemeLinkInput, ...], Field(max_length=8000)] = ()
    events: Annotated[tuple[ThemeEventInput, ...], Field(max_length=250)] = ()


class SentimentPlan(FixedFields):
    evidence_id: UUID
    snapshot: SentimentSnapshotInput
    policy: SentimentPolicyInput = Field(default_factory=SentimentPolicyInput)


class ThemeCoreRead(FixedFields):
    breadth: FiniteFloat | None
    limit_up_ratio: FiniteFloat | None
    excess: FiniteFloat | None
    new_strong: FiniteFloat | None
    direct_strong: int
    core_feedback: FiniteFloat | None
    core_excess: FiniteFloat | None
    turnover_multiplier: FiniteFloat | None
    turnover_share: FiniteFloat | None
    absolute_return: FiniteFloat | None = None
    benchmark_return: FiniteFloat | None = None


class SentimentCycleRead(FixedFields):
    state: SentimentCycleState
    score: FiniteFloat | None
    change1: FiniteFloat | None
    change3: FiniteFloat | None
    percentiles: dict[str, FiniteFloat | None]
    strong_ratio: FiniteFloat | None
    first_limit_ratio: FiniteFloat | None
    max_streak: int | None
    sealed_median: FiniteFloat | None
    active_median: FiniteFloat | None
    active_tail: FiniteFloat | None
    reasons: tuple[str, ...]
    sealed_gap_up_ratio: FiniteFloat | None = None
    sealed_positive_ratio: FiniteFloat | None = None
    sealed_severe_ratio: FiniteFloat | None = None


class ThemeMeasureRead(FixedFields):
    theme: str
    known_members: int
    observed_members: int
    active_members: int
    active_previous: int | None
    share: FiniteFloat | None
    median_intraday: FiniteFloat | None
    core: ThemeCoreRead | None = None


class SentimentMeasureRead(FixedFields):
    day: date
    eligible: int
    universe: int | None
    suspended: int
    coverage: FiniteFloat | None
    issues: dict[str, int]
    sealed: int
    touched: int
    limit_down: int
    up_rate: FiniteFloat | None
    down_rate: FiniteFloat | None
    up_percentile: FiniteFloat | None
    down_percentile: FiniteFloat | None
    failed_rate: FiniteFloat | None
    promotion_rate: FiniteFloat | None
    promotion_eligible: int
    promotion_unavailable: int
    sealed_next_return: FiniteFloat | None
    active_return: FiniteFloat | None
    opening_feedback: FiniteFloat | None
    high_open_fade: FiniteFloat | None
    high_open_count: int
    severe_loss: FiniteFloat | None
    active_limit_down: FiniteFloat | None
    theme_hhi: FiniteFloat | None
    theme_coverage: FiniteFloat | None
    themes: tuple[ThemeMeasureRead, ...]
    systemic_veto: bool | None
    phase: SentimentPhase | None
    phase_evidence: tuple[str, ...]
    cycle: SentimentCycleRead | None = None
    portfolio_veto: bool | None = None


class ThemeEventFeedbackRead(FixedFields):
    event_id: str
    theme: str
    occurred_at: AwareDatetime
    first_public_at: AwareDatetime
    judgment_at: AwareDatetime
    evidence_id: UUID
    state: EventState
    initial_feedback_on: date | None
    initial_median_intraday: FiniteFloat | None
    initial_active: int | None
    latest_feedback_on: date | None
    latest_median_intraday: FiniteFloat | None
    latest_active: int | None
    latest_share: FiniteFloat | None
    excess_active: int | None
    ended_on: date | None
    event_score: int | None = None
    reaction_age: int | None = None
    pre_event_percentile: FiniteFloat | None = None


class SentimentCandidateRead(FixedFields):
    symbol: StockCode
    return_ratio: FiniteFloat
    relative_strength: FiniteFloat
    turnover_yuan: FiniteFloat | None
    themes: tuple[str, ...]
    event_id: str | None
    gates: dict[str, bool | None]
    variants: dict[str, bool | None]
    signal_at: AwareDatetime | None
    planned_open_at: AwareDatetime | None
    score: FiniteFloat | None = None
    score_components: dict[str, FiniteFloat | None] | None = None
    variant_scores: dict[str, FiniteFloat | None] | None = None
    variant_events: dict[str, str] | None = None
    variant_themes: dict[str, str] | None = None


class SentimentAssessmentRead(FixedFields):
    engine_version: str
    scope: SentimentScope
    segment: SentimentSegmentInput
    formed_on: date
    as_of: AwareDatetime
    latest: SentimentMeasureRead
    observations: tuple[SentimentMeasureRead, ...]
    events: tuple[ThemeEventFeedbackRead, ...]
    candidates: tuple[SentimentCandidateRead, ...]
    holding_windows: tuple[int, ...]


class FrozenSentimentStudy(FixedFields):
    plan: SentimentPlan
    result: SentimentAssessmentRead


class SentimentReview(FixedFields):
    formed_on: date
    scope: SentimentScope
    evidence_id: UUID
    event_evidence: tuple[UUID, ...]
    state: Literal["cash", "observe", "research", "source_unavailable"]
    phase: SentimentPhase | None
    candidate_count: int
    cycle_state: SentimentCycleState | None = None
    cycle_score: FiniteFloat | None = None
    module_counts: dict[SentimentModule, int] | None = None
    engine_version: str | None = None
    segment: SentimentSegmentInput | None = None
    coverage: FiniteFloat | None = None
    verified_events: int | None = None


class SentimentStudyDetail(FrozenSentimentStudy):
    review: SentimentReview


class SentimentBoardItem(FixedFields):
    project_id: UUID
    version_id: UUID
    title: str
    review: SentimentReview


class SentimentBoardRead(FixedFields):
    items: tuple[SentimentBoardItem, ...]
    truncated: bool
