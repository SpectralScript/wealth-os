"""冻结右侧确认与多周期纸面持有实验的私有项目契约。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat

from app.domain.leading_momentum import Code, StockCode
from app.domain.leading_momentum_replay import (
    LeadingExecutionBarInput,
    LeadingExecutionStockInput,
    LeadingReplayCostInput,
    RawPrice,
)
from app.domain.research_judgments import RequiredText
from app.domain.research_projects import ShortText
from app.domain.sentiment_replay import (
    SentimentDailyMarkInput,
    SentimentMinuteInput,
    SentimentQueueInput,
)
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_routing import SubStrategyCode

FeedbackSessions = Annotated[int, Field(ge=1, le=60)]
HoldingSessions = Annotated[int, Field(ge=1, le=500)]
WindowMode = Literal["stock_open", "stock_minute", "equity_etf_open"]
WindowVariant = Literal["baseline", "fixed_time", "time_price", "time_residual"]


class HoldingPolicyInput(FixedFields):
    confirmation_limit: Annotated[int, Field(ge=1, le=250)]
    feedback_windows: Annotated[tuple[FeedbackSessions, ...], Field(min_length=1, max_length=4)]
    review_after: FeedbackSessions
    holding_windows: Annotated[tuple[HoldingSessions, ...], Field(min_length=1, max_length=6)]
    price_floor_r: Annotated[FiniteFloat, Field(ge=-20, le=20)] = 0
    residual_floor: Annotated[FiniteFloat, Field(ge=-3, le=3)] = 0


class HoldingCreate(FixedFields):
    title: ShortText
    hypothesis_id: UUID
    strategy: SubStrategyCode
    confirmation_rule: RequiredText
    holding_hypothesis: RequiredText
    design: Literal["historical", "prospective"] = "historical"
    policy: HoldingPolicyInput | None = None
    cost: LeadingReplayCostInput = Field(default_factory=LeadingReplayCostInput)


class HoldingCandidateInput(FixedFields):
    case_id: Code
    symbol: StockCode
    mode: WindowMode
    discovered_at: AwareDatetime
    risk_price: RawPrice


class HoldingCohortInput(FixedFields):
    evidence_id: UUID
    as_of: AwareDatetime
    calendar: Annotated[tuple[date, ...], Field(min_length=2, max_length=820)]
    candidates: Annotated[tuple[HoldingCandidateInput, ...], Field(min_length=1, max_length=80)]


class HoldingConfirmationInput(FixedFields):
    case_id: Code
    evidence_id: UUID
    observed_at: AwareDatetime
    known_at: AwareDatetime
    decision: Literal["passed", "rejected"]
    reason: RequiredText


class HoldingFeedbackInput(FixedFields):
    case_id: Code
    day: date
    range_start: AwareDatetime
    known_at: AwareDatetime
    high: RawPrice
    low: RawPrice
    close: RawPrice
    source_version: Code
    corporate_action: bool = False
    residual: FiniteFloat | None = None
    residual_start: AwareDatetime | None = None
    model_known_at: AwareDatetime | None = None
    model_version: Code | None = None


class HoldingBarInput(LeadingExecutionBarInput):
    volume_known_at: AwareDatetime
    source_version: Code


class HoldingReplayInput(FixedFields):
    evidence_id: UUID
    as_of: AwareDatetime
    origin: Literal["synthetic", "project_evidence"]
    confirmations: Annotated[tuple[HoldingConfirmationInput, ...], Field(max_length=80)] = ()
    feedback: Annotated[tuple[HoldingFeedbackInput, ...], Field(max_length=12000)] = ()
    instruments: Annotated[tuple[LeadingExecutionStockInput, ...], Field(max_length=80)] = ()
    daily: Annotated[tuple[HoldingBarInput, ...], Field(max_length=24000)] = ()
    quotes: Annotated[tuple[SentimentMinuteInput, ...], Field(max_length=10000)] = ()
    marks: Annotated[tuple[SentimentDailyMarkInput, ...], Field(max_length=12000)] = ()
    queues: Annotated[tuple[SentimentQueueInput, ...], Field(max_length=10000)] = ()


class HoldingFeedbackRead(FixedFields):
    sessions: int
    through: date | None
    decision_at: AwareDatetime | None
    state: str
    ranges_observed: int
    residuals_observed: int
    mfe_r: FiniteFloat | None
    mae_r: FiniteFloat | None
    close_r: FiniteFloat | None
    close: Decimal | None
    residual_sum: FiniteFloat | None
    bucket: str | None


class HoldingEntryRead(FixedFields):
    scheduled_at: AwareDatetime
    filled_at: AwareDatetime | None
    price: Decimal | None
    quantity: int
    status: str
    reason: str | None
    identity: str | None
    fees: Decimal | None = None


class HoldingExecutionRead(FixedFields):
    entry: HoldingEntryRead
    status: str
    reason: str | None
    scheduled_exit_at: AwareDatetime | None
    exit_at: AwareDatetime | None
    exit_price: Decimal | None
    sold: int
    remaining: int
    fees: Decimal
    net_return: Decimal | None


class HoldingVariantRead(FixedFields):
    variant: WindowVariant
    horizon: int
    rule_state: str
    decided_at: AwareDatetime | None
    planned_sessions: int | None
    execution: HoldingExecutionRead


class HoldingCaseRead(FixedFields):
    case_id: str
    symbol: str
    discovered_at: AwareDatetime
    confirmation_deadline: date | None
    confirmed_at: AwareDatetime | None
    confirmation_sessions: int | None
    confirmation_state: str
    entry: HoldingEntryRead | None
    risk_price: Decimal
    risk_distance: Decimal | None
    feedback: tuple[HoldingFeedbackRead, ...]
    variants: tuple[HoldingVariantRead, ...]
    confirmation: HoldingConfirmationInput | None = None


class HoldingComparisonRead(FixedFields):
    variant: WindowVariant
    horizon: int
    entered: int
    measured: int
    shortened: int
    cash: int
    unknown: int
    mean_net: FiniteFloat | None
    paired_count: int
    paired_delta: FiniteFloat | None
    mean_holding_sessions: FiniteFloat | None


class HoldingLandmarkRead(FixedFields):
    window: int
    bucket: str
    observations: int
    resolved: int
    mean_forward_return: FiniteFloat | None


class HoldingReportRead(FixedFields):
    version: str
    cases: tuple[HoldingCaseRead, ...]
    comparisons: tuple[HoldingComparisonRead, ...]
    landmarks: tuple[HoldingLandmarkRead, ...]


class HoldingStudyRead(HoldingCreate):
    id: UUID
    policy: HoldingPolicyInput
    hypothesis_title: ShortText
    created_at: AwareDatetime
    candidate_count: int
    cohort_frozen_at: AwareDatetime | None
    cohort_evidence_id: UUID | None
    evaluated_at: AwareDatetime | None
    origin: Literal["synthetic", "project_evidence"] | None


class HoldingStudyDetail(HoldingStudyRead):
    cohort: HoldingCohortInput | None
    fingerprint: str | None
    result_evidence_id: UUID | None
    source_available: bool | None
    report: HoldingReportRead | None
    observation_revision: int | None = None
    observed_through: AwareDatetime | None = None


class HoldingStudyPage(FixedFields):
    items: tuple[HoldingStudyRead, ...]
    next_cursor: UUID | None


class HoldingInputs(FixedFields):
    cohort: HoldingCohortInput
    replay: HoldingReplayInput | None
