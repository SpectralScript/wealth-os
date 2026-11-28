"""个人研究训练、匿名案例及过程归因契约。"""

from typing import Annotated, Literal, Self, get_args
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, model_validator

from app.domain.holding_research import HoldingExecutionRead, HoldingFeedbackRead
from app.domain.research_judgments import RequiredText
from app.domain.research_projects import ShortText
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_routing import RoutingMarket, SubStrategyCode, SubStrategyRead

TrainingTrack = Literal["foundations", "A", "B", "C", "D", "E", "F", "portfolio"]
TrainingStage = Literal["foundation", "T1", "T2", "T3", "T4", "T5", "T6", "portfolio"]
TrainingOrigin = Literal["historical", "demo"]
TrainingState = Literal["awaiting", "sealed", "revealed", "reviewed"]
CaseOutcome = Literal["gain", "loss", "flat", "no_fill", "unresolved"]
CaseType = Literal[
    "industry_trend",
    "earnings_drift",
    "sector_strength",
    "leader_trend",
    "false_breakout",
    "normal_pullback",
    "sector_fade",
    "recovery_success",
    "recovery_failure",
    "value_trap",
    "limit_up_unfilled",
    "limit_down_locked",
    "reentry",
    "other",
]
ErrorCode = Literal[
    "ERR01",
    "ERR02",
    "ERR03",
    "ERR04",
    "ERR05",
    "ERR06",
    "ERR07",
    "ERR08",
    "ERR09",
    "ERR10",
    "ERR11",
    "ERR12",
    "ERR13",
    "ERR14",
    "ERR15",
    "ERR16",
]
ERROR_CODES: tuple[ErrorCode, ...] = get_args(ErrorCode)


class TrainingContext(FixedFields):
    case_id: ShortText
    evidence_id: UUID
    anonymous_excerpt: RequiredText


class TrainingImport(FixedFields):
    project_id: UUID
    study_id: UUID
    contexts: Annotated[tuple[TrainingContext, ...], Field(max_length=80)] = ()

    @model_validator(mode="after")
    def unique_context(self) -> Self:
        if len({row.case_id for row in self.contexts}) != len(self.contexts):
            raise ValueError("同一候选只可登记一份匿名研究材料。")
        return self


class TrainingImportRead(FixedFields):
    cohort_count: int
    added: int
    missing_context: int


class TrainingPrice(FixedFields):
    session: int
    index: FiniteFloat


class TrainingPreview(FixedFields):
    prices: tuple[TrainingPrice, ...]
    context: str | None = None


class TrainingStudySource(FixedFields):
    project_id: UUID
    study_id: UUID


class TrainingOutcomeRead(FixedFields):
    classification: CaseOutcome
    formed_at: AwareDatetime | None = None
    symbol: str | None = None
    source: TrainingStudySource | None = None
    evidence_id: UUID | None = None
    benchmark: str
    horizon: int
    prices: tuple[TrainingPrice, ...]
    execution: HoldingExecutionRead | None = None
    confirmation_state: str | None = None
    feedback: tuple[HoldingFeedbackRead, ...] = ()
    example_net_return: FiniteFloat | None = None
    example_fees: FiniteFloat | None = None
    notes: str | None = None


class TrainingStart(FixedFields):
    strategy: SubStrategyCode | None = None
    origin: TrainingOrigin


class TrainingJudgment(FixedFields):
    market: RoutingMarket
    sector: RequiredText
    strategy: SubStrategyCode | Literal["cash"]
    thesis: RequiredText
    failure: RequiredText
    feedback_sessions: Annotated[int, Field(strict=True, ge=1, le=60)]
    confidence: Literal["low", "medium", "high"]


class TrainingReview(FixedFields):
    case_type: CaseType
    discipline: Literal["followed", "violated", "uncertain"]
    attribution: Literal["supported", "rule_defect", "execution", "market_variance", "insufficient"]
    codes: Annotated[tuple[ErrorCode, ...], Field(max_length=16)] = ()
    analysis: RequiredText
    improvement: RequiredText

    @model_validator(mode="after")
    def validate_codes(self) -> Self:
        if len(set(self.codes)) != len(self.codes):
            raise ValueError("归因代码不可重复。")
        if "ERR14" in self.codes and (
            self.codes != ("ERR14",)
            or self.discipline != "followed"
            or self.attribution != "market_variance"
        ):
            raise ValueError("正常概率性亏损须单独记录，并确认规则遵守和随机波动归因。")
        if "ERR12" in self.codes and self.discipline != "violated":
            raise ValueError("记录违反预定义规则时，纪律结论须一致。")
        return self


class TrainingAttemptSummary(FixedFields):
    id: UUID
    strategy: SubStrategyCode | None
    origin: TrainingOrigin
    state: TrainingState
    started_at: AwareDatetime
    reviewed_at: AwareDatetime | None = None
    case_type: CaseType | None = None
    codes: tuple[ErrorCode, ...] = ()
    outcome: CaseOutcome | None = None


class TrainingAttemptRead(TrainingAttemptSummary):
    preview: TrainingPreview
    judgment: TrainingJudgment | None = None
    judged_at: AwareDatetime | None = None
    revealed_at: AwareDatetime | None = None
    result: TrainingOutcomeRead | None = None
    review: TrainingReview | None = None
    current_source_available: bool | None = None


class TrainingAttemptPage(FixedFields):
    items: tuple[TrainingAttemptSummary, ...]
    next_cursor: UUID | None


class TrainingMilestoneSubmit(FixedFields):
    track: TrainingTrack
    stage: TrainingStage
    submission: RequiredText
    self_review: RequiredText
    attempts: Annotated[tuple[UUID, ...], Field(max_length=12)] = ()
    study: TrainingStudySource | None = None


class TrainingMilestoneRead(TrainingMilestoneSubmit):
    completed_at: AwareDatetime


class TrainingStageRead(FixedFields):
    code: TrainingStage
    title: str
    task: str
    criterion: str


class TrainingTrackRead(FixedFields):
    code: TrainingTrack
    title: str
    topics: str
    goal: str
    prior: tuple[TrainingTrack, ...] = ()
    stages: tuple[TrainingStage, ...]


class TrainingCoverage(FixedFields):
    strategy: SubStrategyCode
    historical: int
    practiced: int
    remaining: int
    demo_available: int


class TrainingOverview(FixedFields):
    can_manage: bool
    case_target: int
    tracks: tuple[TrainingTrackRead, ...]
    stages: tuple[TrainingStageRead, ...]
    definitions: tuple[SubStrategyRead, ...]
    coverage: tuple[TrainingCoverage, ...]
    milestones: tuple[TrainingMilestoneRead, ...]
    errors: dict[ErrorCode, int]
    normal_losses: int
