"""人工结果核验、冻结外部事实与复盘行动。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from app.domain.adjustment_proposals import Digest
from app.domain.investment_decisions import DecisionSummary, FrozenOpportunity
from app.domain.portfolio_opening import Memo, OpeningFields
from app.domain.portfolio_performance import (
    PerformanceBenchmark,
    PerformanceTrade,
    PeriodPerformanceNative,
)
from app.domain.portfolio_risk import Id

OutcomeStatus = Literal["completed", "partial", "not_executed", "deviated"]
StatementHash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
MAX_TRADE_LINKS = 12


class ReviewTradeRef(OpeningFields):
    batch_id: Id
    posting_id: Id
    row_number: Annotated[int, Field(ge=1, le=1000)]


class ReviewBenchmark(OpeningFields):
    reference_id: Id
    symbol: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, to_upper=True, pattern=r"^[A-Z0-9][A-Z0-9._-]{0,39}$"
        ),
    ]


class OutcomeSources(OpeningFields):
    portfolio_id: Id
    account_id: Id
    decision_id: Id
    decision_evidence_hash: Digest
    trades: Annotated[list[ReviewTradeRef], Field(max_length=MAX_TRADE_LINKS)]
    actual_valuation_id: Id | None = None
    benchmark: ReviewBenchmark | None = None

    @model_validator(mode="after")
    def check_selection(self) -> "OutcomeSources":
        keys = {(row.posting_id, row.row_number) for row in self.trades}
        if len(keys) != len(self.trades):
            raise ValueError("请勿重复关联相同确认回执的成交行。")
        if self.benchmark is not None and self.actual_valuation_id is None:
            raise ValueError("归因需要执行后的固定估值。")
        return self


class ImprovementActionCreate(OpeningFields):
    description: Memo
    due_on: date | None = None


class ImprovementAction(ImprovementActionCreate):
    id: Id
    owner_id: Id


class OutcomeCreate(OutcomeSources):
    evidence_hash: Digest
    replaces_id: Id | None = None
    status: OutcomeStatus
    assessment: Memo
    difference: Memo | None = None
    review: Memo
    actions: Annotated[list[ImprovementActionCreate], Field(max_length=5)]

    @model_validator(mode="after")
    def check_status(self) -> "OutcomeCreate":
        if bool(self.trades) != (self.status != "not_executed"):
            raise ValueError("已执行结果须至少关联一条成交，未执行结果须清空成交选择。")
        if self.status in {"partial", "deviated"} and not self.difference:
            raise ValueError("部分完成或存在偏差时须记录差异及原因。")
        return self


class ReviewTradeEvidence(ReviewTradeRef):
    statement_sha256: StatementHash
    source_file_name: str
    confirmed_at: datetime
    external_id: str
    trade: PerformanceTrade


class ReviewWeight(OpeningFields):
    instrument_id: str
    symbol: str
    target_weight: float | None
    actual_weight: Decimal


class ReviewValuationEvidence(OpeningFields):
    id: Id
    valuation_hash: Digest
    checkpoint_id: Id
    valued_at: datetime
    weights: list[ReviewWeight]


class ReviewAttribution(OpeningFields):
    state: Literal["ready", "unavailable"]
    reason: str | None = None
    benchmark: PerformanceBenchmark | None = None
    source_identity: str | None = None
    result: PeriodPerformanceNative | None = None


class OutcomeEvidence(OpeningFields):
    contract: Literal["wealth-os.decision-outcome-evidence/v1"] = (
        "wealth-os.decision-outcome-evidence/v1"
    )
    portfolio_id: Id
    account_id: Id
    opportunity: FrozenOpportunity | None = None
    decision: DecisionSummary
    decision_evidence_hash: Digest
    decision_retired_at: datetime | None = None
    decision_valuation_id: Id
    decision_valuation_hash: Digest
    decision_risk_id: Id
    trades: list[ReviewTradeEvidence]
    actual_valuation: ReviewValuationEvidence | None = None
    attribution: ReviewAttribution | None = None


class OutcomePreview(OpeningFields):
    evidence: OutcomeEvidence
    evidence_hash: Digest


class OutcomeSummary(OpeningFields):
    id: Id
    decision_id: Id
    status: OutcomeStatus
    recorded_at: datetime
    superseded_at: datetime | None = None


class OutcomeRead(OutcomeSummary):
    recorded_by: Id
    evidence: OutcomeEvidence
    evidence_hash: Digest
    assessment: Memo
    difference: Memo | None
    review: Memo
    actions: list[ImprovementAction]
    replaces_id: Id | None
    replaced_by_id: Id | None = None
    reversed_posting_ids: list[Id]


class OutcomePage(OpeningFields):
    items: list[OutcomeSummary]
    next_cursor: Id | None = None
