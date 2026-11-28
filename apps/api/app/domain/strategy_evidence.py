"""策略版本的实证复核与候选资格。"""

from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from app.domain.research_judgments import RequiredText
from app.domain.research_projects import ShortText
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_certification import StrategyCertificationRead
from app.domain.strategy_routing import (
    SUB_STRATEGIES_BY_CODE,
    StrategyFamily,
    StrategyRoutingScope,
    SubStrategyRead,
)
from app.domain.strategy_versions import Hash

EvidenceStage = Literal[
    "independent_replication", "execution_backtest", "out_of_sample", "forward_validation"
]
EvidenceOutcome = Literal["passed", "failed", "inconclusive"]
LiveEvidenceOutcome = Literal["missing", "unavailable", "passed", "failed", "inconclusive"]
EvidenceDisposition = Literal["observe", "candidate"]
STAGES: tuple[EvidenceStage, ...] = get_args(EvidenceStage)

RevenueSource = Literal[
    "enterprise_value_growth",
    "information_repricing",
    "industry_selection",
    "trend_persistence",
    "common_factor_recovery",
    "idiosyncratic_reversal",
    "short_term_behavioral_premium",
]
REVENUE_SOURCES_BY_FAMILY: dict[StrategyFamily, tuple[RevenueSource, ...]] = {
    "fundamental_revaluation": ("information_repricing", "enterprise_value_growth"),
    "sector_etf_rotation": ("industry_selection",),
    "leadership_momentum": ("trend_persistence",),
    "market_rebound": ("common_factor_recovery",),
    "stock_reversal": ("idiosyncratic_reversal",),
    "sentiment_events": ("short_term_behavioral_premium",),
}

EdgeLayer = Literal[
    "information_fundamentals", "statistics_behavior", "timing_selection", "risk_execution"
]
EDGE_LAYERS: tuple[EdgeLayer, ...] = get_args(EdgeLayer)


class StrategyEdgeConditions(FixedFields):
    universe: RequiredText
    market_environment: RequiredText
    signal: RequiredText
    execution: RequiredText
    holding_and_exit: RequiredText
    costs_and_constraints: RequiredText


class StrategyEdgeCheck(FixedFields):
    layer: EdgeLayer
    conclusion_id: UUID
    outcome: EvidenceOutcome


class StrategyEdgeHypothesis(FixedFields):
    revenue_source: RevenueSource
    conditions: StrategyEdgeConditions
    benchmark: RequiredText
    checks: Annotated[list[StrategyEdgeCheck], Field(max_length=len(EDGE_LAYERS))]

    @model_validator(mode="after")
    def check_distinct_findings(self) -> "StrategyEdgeHypothesis":
        if len({check.layer for check in self.checks}) != len(self.checks):
            raise ValueError("每层交易优势只能关联一项结论。")
        if len({check.conclusion_id for check in self.checks}) != len(self.checks):
            raise ValueError("请为四层交易优势分别关联独立的研究结论。")
        return self


class StrategyEvidenceCheck(FixedFields):
    stage: EvidenceStage
    conclusion_id: UUID
    outcome: EvidenceOutcome


class StrategyEvidenceAssessment(FixedFields):
    family: StrategyFamily
    project_id: UUID
    checks: Annotated[list[StrategyEvidenceCheck], Field(max_length=len(STAGES))]
    disposition: EvidenceDisposition
    reason: RequiredText
    edge_hypothesis: StrategyEdgeHypothesis | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    certification_risk_conclusion_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    routing_scope: StrategyRoutingScope | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def check_distinct_findings(self) -> "StrategyEvidenceAssessment":
        if len({check.stage for check in self.checks}) != len(self.checks):
            raise ValueError("同一验证环节只能关联一项结论。")
        if len({check.conclusion_id for check in self.checks}) != len(self.checks):
            raise ValueError("请为每个验证环节关联独立的研究结论。")
        if (
            self.edge_hypothesis
            and self.edge_hypothesis.revenue_source not in REVENUE_SOURCES_BY_FAMILY[self.family]
        ):
            raise ValueError("主要收益来源须对应所选策略类型。")
        if self.certification_risk_conclusion_id is not None and (
            self.certification_risk_conclusion_id in {check.conclusion_id for check in self.checks}
            or self.edge_hypothesis
            and self.certification_risk_conclusion_id
            in {check.conclusion_id for check in self.edge_hypothesis.checks}
        ):
            raise ValueError("人工风险结论须独立于验证环节和四层优势结论。")
        if self.routing_scope is not None:
            code = self.routing_scope.sub_strategy
            if SUB_STRATEGIES_BY_CODE[code].family != self.family:
                raise ValueError("子策略须归属于所选策略类型。")
            sources = {"A1": "information_repricing", "A2": "enterprise_value_growth"}
            if (
                self.edge_hypothesis
                and code in sources
                and self.edge_hypothesis.revenue_source != sources[code]
            ):
                raise ValueError("主要收益来源须与 A1 或 A2 的交易机制一致。")
        return self


class StrategyEvidenceCommand(StrategyEvidenceAssessment):
    expected_revision: Annotated[int, Field(strict=True, ge=0, le=2_147_483_646)]


class StrategyEvidenceFinding(FixedFields):
    check: StrategyEvidenceCheck
    title: ShortText
    conclusion_version: int
    evidence_ids: list[UUID]


class StrategyEvidenceRevision(FixedFields):
    revision: int
    artifact_id: Hash
    assessment: StrategyEvidenceAssessment
    findings: list[StrategyEvidenceFinding]
    project_title: ShortText
    recorded_by: str
    recorded_at: AwareDatetime


class StrategyEvidenceStageRead(FixedFields):
    stage: EvidenceStage
    outcome: LiveEvidenceOutcome
    blockers: list[str]


class StrategyEdgeLayerRead(FixedFields):
    layer: EdgeLayer
    outcome: LiveEvidenceOutcome
    blockers: list[str]
    conclusion_title: ShortText | None


class StrategyEvidenceRead(FixedFields):
    can_review: bool
    status: Literal["unreviewed", "observe", "candidate", "candidate_blocked"]
    stages: list[StrategyEvidenceStageRead]
    edge_layers: list[StrategyEdgeLayerRead]
    revenue_sources_by_family: dict[StrategyFamily, tuple[RevenueSource, ...]]
    routing_definitions: tuple[SubStrategyRead, ...]
    current: StrategyEvidenceRevision | None
    certification: StrategyCertificationRead
    history: list[StrategyEvidenceRevision]
    next_before: int | None
