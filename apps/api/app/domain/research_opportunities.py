"""每日工作台、证据卡、机会处置和审计读模型。"""

from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal, Self, get_args
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, model_validator

from app.domain.holding_research import HoldingFeedbackRead
from app.domain.leading_momentum import Code, StockCode
from app.domain.leading_momentum_replay import RawPrice
from app.domain.research_judgments import EvidenceCategory, EvidenceDirection, RequiredText
from app.domain.research_projects import ReferenceState, ShortText
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_evidence import REVENUE_SOURCES_BY_FAMILY, RevenueSource
from app.domain.strategy_routing import (
    SUB_STRATEGIES_BY_CODE,
    MarketBlocker,
    MarketFit,
    MarketRisk,
    MarketStatus,
    RoutingMarket,
    RoutingMarketFacts,
    StrategyFamily,
    SubStrategyCode,
    SubStrategyRead,
)
from app.domain.strategy_versions import Hash

OpportunityState = Literal[
    "observed",
    "researching",
    "confirming",
    "review",
    "paper",
    "monitoring",
    "invalidated",
    "closed",
    "reviewed",
]
OpportunityCheckCode = Literal[
    "market_fit",
    "certified_edge",
    "profit_driver",
    "right_confirmation",
    "verified_facts",
    "historical_risk",
    "failure_condition",
    "holding_exit",
    "execution_feasibility",
    "portfolio_human",
]
CHECK_CODES: tuple[OpportunityCheckCode, ...] = get_args(OpportunityCheckCode)

TRANSITIONS: dict[OpportunityState, tuple[OpportunityState, ...]] = {
    "observed": ("researching", "invalidated", "closed"),
    "researching": ("confirming", "invalidated", "closed"),
    "confirming": ("review", "researching", "invalidated", "closed"),
    "review": ("paper", "confirming", "researching", "invalidated", "closed"),
    "paper": ("monitoring", "invalidated", "closed"),
    "monitoring": ("invalidated", "closed"),
    "invalidated": ("closed", "reviewed"),
    "closed": ("reviewed",),
    "reviewed": (),
}
PAPER_CHECKS: frozenset[OpportunityCheckCode] = frozenset(
    (
        "market_fit",
        "profit_driver",
        "right_confirmation",
        "verified_facts",
        "failure_condition",
        "holding_exit",
        "execution_feasibility",
        "portfolio_human",
    )
)
RoutinePhase = Literal["pre_open", "intraday", "post_close", "weekly", "monthly", "quarterly"]
ROUTINE_PHASES: tuple[RoutinePhase, ...] = get_args(RoutinePhase)
DeskReason = Literal[
    "market_risk",
    "market_data",
    "market_confirmation",
    "no_qualified_edge",
    "case_review_required",
    "qualified_research",
]


class DailyMarketLeader(FixedFields):
    symbol: str
    name: str
    relative_log_return20: FiniteFloat


class DailyMarket(FixedFields):
    status: MarketStatus
    trade_date: date | None = None
    environment: RoutingMarket | None = None
    engine_version: str | None = None
    risk: MarketRisk | None = None
    blocker: MarketBlocker | None = None
    breadth20: FiniteFloat | None = None
    breadth_sample: int | None = None
    retention: FiniteFloat | None = None
    dispersion: FiniteFloat | None = None
    dispersion_band: Literal["high", "low"] | None = None
    leaders: tuple[DailyMarketLeader, ...] = ()


@dataclass(frozen=True, slots=True)
class DailyMarketSnapshot:
    summary: DailyMarket
    routing: RoutingMarketFacts


class DailyFamilyRoute(FixedFields):
    family: StrategyFamily
    status: Literal["paused", "observe", "experiment", "paper", "needs_evidence", "review"]
    market_fit: MarketFit | None
    version_count: int
    active_paper_count: int


class DailyRoutineCreate(FixedFields):
    phase: RoutinePhase
    note: RequiredText


class DailyRoutineRead(DailyRoutineCreate):
    id: UUID
    period_start: date
    recorded_at: AwareDatetime
    decision: Literal["cash", "research"]
    reason: DeskReason | None = None
    market: DailyMarket
    families: tuple[DailyFamilyRoute, ...] = ()
    snapshot_hash: Hash


class DailyRoutine(FixedFields):
    phase: RoutinePhase
    period_start: date
    last_entry: DailyRoutineRead | None


class ResearchDesk(FixedFields):
    as_of: AwareDatetime
    decision: Literal["cash", "research"]
    reason: DeskReason
    market: DailyMarket
    families: tuple[DailyFamilyRoute, ...]
    routine: tuple[DailyRoutine, ...]
    counts: dict[OpportunityState, int]
    can_manage: bool
    definitions: tuple[SubStrategyRead, ...]
    revenue_sources_by_family: dict[StrategyFamily, tuple[RevenueSource, ...]]


class OpportunityCreate(FixedFields):
    project_id: UUID
    hypothesis_id: UUID
    symbol: StockCode
    primary: SubStrategyCode
    auxiliary: Annotated[tuple[SubStrategyCode, ...], Field(max_length=12)] = ()
    revenue_source: RevenueSource
    headline: ShortText
    confirmation_rule: RequiredText
    counterargument: RequiredText
    risk_price: RawPrice
    feedback_sessions: Annotated[int, Field(strict=True, ge=1, le=60)]
    holding_sessions: Annotated[int, Field(strict=True, ge=1, le=500)]
    exit_rule: RequiredText
    planned_protection_arm: Code | None = None

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if self.primary in self.auxiliary or len(set(self.auxiliary)) != len(self.auxiliary):
            raise ValueError("辅助策略标签须独立于主策略，且不能重复。")
        family = SUB_STRATEGIES_BY_CODE[self.primary].family
        special = {"A1": "information_repricing", "A2": "enterprise_value_growth"}
        if self.revenue_source not in REVENUE_SOURCES_BY_FAMILY[family] or (
            self.primary in special and self.revenue_source != special[self.primary]
        ):
            raise ValueError("盈利机制须与唯一主策略相符。")
        if self.feedback_sessions > self.holding_sessions:
            raise ValueError("反馈窗口不可晚于预设持有窗口。")
        return self


class OpportunityOriginal(OpportunityCreate):
    instrument_id: UUID
    instrument_name: ShortText
    hypothesis_title: ShortText
    hypothesis_version: int
    thesis: RequiredText
    falsification: RequiredText
    predecessor_id: UUID | None = None
    observed_market: DailyMarket
    observed_at: AwareDatetime


class OpportunityRiskLink(FixedFields):
    portfolio_id: UUID
    account_id: UUID
    assessment_id: UUID


class OpportunityHoldingLink(FixedFields):
    study_id: UUID
    case_id: Code
    protection_id: UUID | None = None
    protection_arm: Code | None = None

    @model_validator(mode="after")
    def validate_protection(self) -> Self:
        if (self.protection_id is None) != (self.protection_arm is None):
            raise ValueError("退出研究和固定对照组须同时指定。")
        return self


class OpportunityLinks(FixedFields):
    strategy_version_id: UUID | None = None
    confirmation_id: UUID | None = None
    facts: Annotated[tuple[UUID, ...], Field(max_length=8)] = ()
    execution_id: UUID | None = None
    return_conclusion_id: UUID | None = None
    edge_study_id: UUID | None = None
    human_risk_conclusion_id: UUID | None = None
    risk: OpportunityRiskLink | None = None
    holding: OpportunityHoldingLink | None = None
    attribution_conclusion_id: UUID | None = None
    attribution_evidence_id: UUID | None = None

    @model_validator(mode="after")
    def validate_proofs(self) -> Self:
        if len(set(self.facts)) != len(self.facts):
            raise ValueError("证据事实不可重复。")
        categories = (
            self.confirmation_id,
            self.execution_id,
            self.return_conclusion_id,
            self.human_risk_conclusion_id,
            self.attribution_conclusion_id,
            self.attribution_evidence_id,
        )
        supplied = [item for item in categories if item]
        if len(supplied) != len(set(supplied)):
            raise ValueError("确认、成交、收益、风险与复盘各需独立依据。")
        return self


class OpportunityDisposition(FixedFields):
    expected_revision: Annotated[int, Field(strict=True, ge=1, le=2_147_483_646)]
    target: OpportunityState
    reason: RequiredText
    links: OpportunityLinks


class OpportunityCheck(FixedFields):
    code: OpportunityCheckCode
    status: Literal["passed", "pending", "blocked"]
    reason: str


class OpportunityEdgeRead(FixedFields):
    study_id: UUID
    title: ShortText
    sample_count: int
    effective_samples: FiniteFloat
    net_expectancy: FiniteFloat | None
    tail_loss: FiniteFloat | None
    health: Literal["insufficient", "normal", "watch", "pause", "review"] | None


class OpportunityProof(FixedFields):
    id: UUID
    title: ShortText
    statement: RequiredText
    direction: EvidenceDirection
    category: EvidenceCategory
    known_at: AwareDatetime
    source_state: ReferenceState


class OpportunityPaperResult(FixedFields):
    status: Literal["entry", "closed", "unavailable"]
    filled_at: AwareDatetime | None = None
    entry_identity: str | None = None
    quantity: int | None = None
    exited_at: AwareDatetime | None = None
    remaining: int | None = None
    net_return: str | None = None
    feedback: HoldingFeedbackRead | None = None


class OpportunitySummary(FixedFields):
    id: UUID
    project_id: UUID
    headline: ShortText
    symbol: StockCode
    primary: SubStrategyCode
    state: OpportunityState
    holds_paper_slot: bool
    revision: int
    updated_at: AwareDatetime


class OpportunityEvent(FixedFields):
    revision: int
    previous: OpportunityState | None
    target: OpportunityState
    recorded_at: AwareDatetime
    reason: RequiredText
    links: OpportunityLinks
    market: DailyMarket
    checks: tuple[OpportunityCheck, ...]
    paper_result: OpportunityPaperResult | None = None
    edge: OpportunityEdgeRead | None = None
    proofs: tuple[OpportunityProof, ...] = ()


class OpportunityRead(OpportunitySummary):
    original: OpportunityOriginal
    links: OpportunityLinks
    checks: tuple[OpportunityCheck, ...]
    paper_result: OpportunityPaperResult | None = None
    edge: OpportunityEdgeRead | None = None
    proofs: tuple[OpportunityProof, ...] = ()
    transitions: tuple[OpportunityState, ...]
    paper_allowed: bool
    qualified_for_research: bool
    history: tuple[OpportunityEvent, ...]
    next_before: int | None
    can_manage: bool


class OpportunityPage(FixedFields):
    items: tuple[OpportunitySummary, ...]
    next_cursor: UUID | None


class DailyRoutinePage(FixedFields):
    items: tuple[DailyRoutineRead, ...]
    next_cursor: UUID | None
