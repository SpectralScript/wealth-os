"""人工决定与冻结证据的业务契约。"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import model_validator

from app.domain.adjustment_proposals import AdjustmentProposalRead, Digest, Scenario
from app.domain.portfolio_opening import Memo, OpeningFields
from app.domain.portfolio_risk import Id
from app.domain.research_opportunities import OpportunityState
from app.domain.research_projects import ResearchResultIdentity
from app.domain.research_synthesis import ResearchConclusionDetail

DecisionChoice = Literal["approved", "rejected", "deferred"]
DecisionLifecycle = Literal["current", "withdrawn", "superseded"]


class DecisionSources(OpeningFields):
    portfolio_id: Id
    account_id: Id
    proposal_id: Id
    research_project_id: UUID | None = None
    research_conclusion_id: UUID | None = None
    opportunity_id: UUID | None = None
    quant_run_id: UUID | None = None

    @model_validator(mode="after")
    def check_research_scope(self) -> "DecisionSources":
        if (self.research_project_id is None) != (self.research_conclusion_id is None):
            raise ValueError("研究证据须同时指定项目和结论版本。")
        return self


class DecisionResearchEvidence(OpeningFields):
    project_id: UUID
    project_title: str
    conclusion: ResearchConclusionDetail


class DecisionQuantEvidence(ResearchResultIdentity):
    run_id: UUID


class FrozenOpportunity(OpeningFields):
    id: UUID
    project_id: UUID
    revision: int
    headline: str
    symbol: str
    state: OpportunityState
    reason: str
    recorded_at: datetime
    hypothesis_id: UUID
    hypothesis_version: int
    thesis: str
    counterargument: str
    falsification: str
    event_hash: Digest


class DecisionEvidence(OpeningFields):
    contract: Literal["wealth-os.decision-evidence/v1"] = "wealth-os.decision-evidence/v1"
    portfolio_id: Id
    account_id: Id
    proposal: AdjustmentProposalRead
    opportunity: FrozenOpportunity | None = None
    research: DecisionResearchEvidence | None = None
    quant: DecisionQuantEvidence | None = None
    approvable_scenarios: list[Scenario]


class DecisionPreview(OpeningFields):
    evidence: DecisionEvidence
    evidence_hash: Digest


class DecisionCreate(DecisionSources):
    evidence_hash: Digest
    outcome: DecisionChoice
    scenario: Scenario | None = None
    reason: Memo
    replaces_id: Id | None = None

    @model_validator(mode="after")
    def check_scenario(self) -> "DecisionCreate":
        if (self.outcome == "approved") != (self.scenario is not None):
            raise ValueError("接受决定须指定一个方案，拒绝或推迟时请保留整体理由。")
        return self


class DecisionWithdraw(OpeningFields):
    evidence_hash: Digest
    reason: Memo


class DecisionSummary(OpeningFields):
    id: Id
    proposal_id: Id
    outcome: DecisionChoice
    scenario: Scenario | None
    lifecycle: DecisionLifecycle
    confirmed_at: datetime
    replaces_id: Id | None


class DecisionRead(DecisionSummary):
    confirmed_by: Id
    evidence: DecisionEvidence
    evidence_hash: Digest
    reason: Memo
    replaced_by_id: Id | None = None
    retired_at: datetime | None = None
    retired_by: Id | None = None
    withdrawal_reason: Memo | None = None


class DecisionPage(OpeningFields):
    items: list[DecisionSummary]
    next_cursor: Id | None = None
