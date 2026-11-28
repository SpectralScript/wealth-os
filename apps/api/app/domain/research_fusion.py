"""冻结投资假设下的主观判断与平行纸面对照。"""

from datetime import date
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints, model_validator

from app.domain.research_judgments import EvidenceCategory, EvidenceDirection, RequiredText
from app.domain.research_projects import ShortText
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_routing import SubStrategyCode

FusionArm = Literal["q", "qh", "h"]
FusionMode = Literal["blind", "forward"]
EvidenceFinding = Literal["supported", "uncertain", "contradicted"]
DiscretionaryDecision = Literal["include", "exclude", "defer"]
NetRate = Annotated[FiniteFloat, Field(ge=-1, le=100)]
CaseCode = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.-]{1,64}$")]


class FusionCreate(FixedFields):
    title: ShortText
    hypothesis_id: UUID
    strategy: SubStrategyCode
    mode: FusionMode
    calendar: Annotated[tuple[date, ...], Field(min_length=2, max_length=750)]
    horizon: Annotated[int, Field(ge=1, le=250)]
    universe: RequiredText
    quant_rule: RequiredText
    human_protocol: RequiredText
    execution_costs: RequiredText

    @model_validator(mode="after")
    def validate_calendar(self) -> Self:
        if self.calendar != tuple(sorted(set(self.calendar))) or self.horizon >= len(self.calendar):
            raise ValueError("交易日历须严格递增，且包含形成及约定持有会话。")
        return self


class FusionCaseInput(FixedFields):
    case_id: CaseCode
    title: ShortText
    formed_at: AwareDatetime
    decision_until: AwareDatetime
    quant_known_at: AwareDatetime
    quant_selected: bool
    risk_veto: bool
    risk_veto_reason: RequiredText | None = None
    evidence_ids: Annotated[tuple[UUID, ...], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def distinct_evidence(self) -> Self:
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("同一观察的证据须唯一。")
        if self.risk_veto != (self.risk_veto_reason is not None):
            raise ValueError("触发共同风险否决时须登记依据。")
        return self


class FusionBatch(FixedFields):
    source_id: UUID
    cases: Annotated[tuple[FusionCaseInput, ...], Field(min_length=1, max_length=200)]


class FusionFinding(FixedFields):
    status: EvidenceFinding
    rationale: RequiredText


class FusionAudit(FixedFields):
    source: FusionFinding
    authenticity: FusionFinding
    timeliness: FusionFinding
    materiality: FusionFinding
    pricing: FusionFinding


class FusionJudgment(FixedFields):
    decision: DiscretionaryDecision
    audit: FusionAudit
    counterargument: RequiredText
    open_question: RequiredText
    minutes: Annotated[int, Field(ge=1, le=1440)]


class FusionEvidenceRead(FixedFields):
    id: UUID | None
    category: EvidenceCategory
    direction: EvidenceDirection
    title: ShortText
    statement: RequiredText
    reference_id: UUID | None
    reference_title: ShortText | None
    known_at: AwareDatetime | None
    lag_minutes: int
    available: bool


class FusionJudgmentRead(FusionJudgment):
    recorded_at: AwareDatetime


class FusionCaseRead(FixedFields):
    case_id: str
    title: str
    evidence: tuple[FusionEvidenceRead, ...]
    state: Literal["awaiting", "late", "recorded", "missing"]
    judgment: FusionJudgmentRead | None
    formed_at: AwareDatetime | None
    decision_until: AwareDatetime | None
    quant_known_at: AwareDatetime | None
    cohort_evidence_id: UUID | None
    quant_selected: bool | None
    risk_veto: bool | None
    risk_veto_reason: RequiredText | None


class FusionOutcome(FixedFields):
    case_id: CaseCode
    known_at: AwareDatetime | None
    if_selected_net_return: NetRate | None
    attempted_arms: tuple[FusionArm, ...] | None


class FusionLedger(FixedFields):
    day: date
    known_at: AwareDatetime
    q: NetRate | None
    qh: NetRate | None
    h: NetRate | None


class FusionReplay(FixedFields):
    evidence_id: UUID
    origin: Literal["synthetic", "project_evidence"]
    as_of: AwareDatetime
    outcomes: Annotated[tuple[FusionOutcome, ...], Field(max_length=200)]
    ledger: Annotated[tuple[FusionLedger, ...], Field(max_length=750)]


class FusionArmRead(FixedFields):
    arm: FusionArm
    selected: int
    opportunities_per_session: FiniteFloat
    selected_outcomes: int
    mean_selected_return: FiniteFloat | None
    positive_missed: int
    missed_return_mean: FiniteFloat | None
    missed_unknown: int
    research_minutes: int
    discipline_covered: int
    discipline_violations: int
    discipline_rate: FiniteFloat | None
    worst_discipline_day_rate: FiniteFloat | None
    complete_sessions: int
    net_return: FiniteFloat | None
    drawdown: FiniteFloat | None
    tail_loss: FiniteFloat | None


class FusionReportRead(FixedFields):
    version: str
    opportunities: int
    selection_sessions: int
    portfolio_sessions: int
    judgments: int
    risk_vetoes: int
    arms: tuple[FusionArmRead, ...]
    hybrid_filtered: int
    hybrid_missing_judgment: int
    hybrid_positive_missed: int
    hybrid_negative_avoided: int
    hybrid_unknown: int
    incremental_net_return: FiniteFloat | None


class FusionStudyRead(FixedFields):
    id: UUID
    title: ShortText
    hypothesis_id: UUID
    hypothesis_title: ShortText
    strategy: SubStrategyCode
    mode: FusionMode
    created_at: AwareDatetime
    sealed_at: AwareDatetime | None
    result_origin: Literal["synthetic", "project_evidence"] | None
    start: date
    end: date


class FusionStudyDetail(FusionStudyRead):
    universe: RequiredText
    quant_rule: RequiredText | None
    human_protocol: RequiredText
    execution_costs: RequiredText
    calendar: tuple[date, ...]
    horizon: int
    cases: tuple[FusionCaseRead, ...]
    report: FusionReportRead | None
    fingerprint: str | None
    result_evidence_id: UUID | None
    sources_available: bool


class FusionStudyPage(FixedFields):
    items: tuple[FusionStudyRead, ...]
    next_cursor: UUID | None
