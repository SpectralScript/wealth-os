"""调整建议冻结证据、用户约束及有界的技术投影。"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.domain.execution_identity import content_hash
from app.domain.portfolio_opening import OpeningFields
from app.domain.portfolio_risk import Id, RiskExposure, RiskLimits
from app.domain.program_run import ProgramRunStatus

OPERATION = "portfolio.adjust"
MAX_SECURITIES = 12
Digest = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
Fraction = Annotated[Decimal, Field(ge=0, le=1, decimal_places=6)]
Turnover = Annotated[Decimal, Field(gt=0, le=1, decimal_places=6)]
Scenario = Literal["minimum_variance", "limited_turnover"]


class AdjustmentPolicy(OpeningFields):
    cash_ceiling: Fraction
    turnover_ceiling: Turnover
    limited_turnover_ceiling: Fraction
    linear_cost_bps: Annotated[Decimal, Field(ge=0, le=1000, decimal_places=2)]

    @field_validator(
        "cash_ceiling", "turnover_ceiling", "limited_turnover_ceiling", "linear_cost_bps"
    )
    @classmethod
    def normalize_rates(cls, value: Decimal) -> Decimal:
        return Decimal(format(value.normalize(), "f"))

    @model_validator(mode="after")
    def check_alternative(self) -> "AdjustmentPolicy":
        if self.limited_turnover_ceiling >= self.turnover_ceiling:
            raise ValueError("低换手方案的上限须小于主方案上限。")
        return self


class AdjustmentProposalCreate(OpeningFields):
    portfolio_id: Id
    account_id: Id
    risk_id: Id
    risk_result_hash: Digest
    policy: AdjustmentPolicy


class AdjustmentEvidence(OpeningFields):
    risk_id: Id
    risk_result_hash: Digest
    risk_run_id: Id
    risk_run_input_hash: Digest
    risk_exception_id: Id | None
    risk_exception_expires_at: datetime | None
    valuation_id: Id
    valuation_hash: Digest
    checkpoint_id: Id
    valued_at: datetime
    limits: RiskLimits
    total_equity: Annotated[Decimal, Field(gt=0)]
    baseline_volatility: Annotated[float, Field(ge=0)]
    exposures: Annotated[list[RiskExposure], Field(min_length=2, max_length=MAX_SECURITIES + 1)]


class AdjustmentInput(OpeningFields):
    contract: Literal["wealth-os.adjustment-input/v1"] = "wealth-os.adjustment-input/v1"
    evidence: AdjustmentEvidence
    policy: AdjustmentPolicy
    covariance: dict[str, dict[str, float]]
    weights: dict[str, float]


@dataclass(frozen=True)
class AdjustmentSubmission:
    input_json: str
    environment_profile_id: str
    idempotency_key: str
    operation = OPERATION
    persist_result = False

    @property
    def request_hash(self) -> str:
        return content_hash(
            {
                "input": self.input_json,
                "profile": self.environment_profile_id,
                "operation": OPERATION,
            }
        )


class AdjustmentConstraint(OpeningFields):
    code: str
    label: str
    value: float
    minimum: float | None
    maximum: float | None
    passed: bool


class AdjustmentNative(OpeningFields):
    optimization_hash: Digest
    cost_hash: Digest
    optimizer: str
    objective_value: Annotated[float, Field(ge=0)]
    annualized_volatility: Annotated[float, Field(ge=0)]
    turnover: Annotated[float, Field(ge=0)]
    weights: dict[str, float]
    traded_notional: Annotated[Decimal, Field(ge=0)]
    estimated_cost: Annotated[Decimal, Field(ge=0)]


class AdjustmentAlternative(OpeningFields):
    scenario: Scenario
    request_hash: Digest
    constraints: Annotated[list[AdjustmentConstraint], Field(max_length=MAX_SECURITIES + 5)]
    native: AdjustmentNative | None = None
    failure_hash: Digest | None = None
    reason_code: str | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> "AdjustmentAlternative":
        failure = (self.failure_hash, self.reason_code, self.reason)
        if self.native is None and not all(failure):
            raise ValueError("未产出目标时必须保留求解依据。")
        if self.native is not None and (
            any(failure) or not all(row.passed for row in self.constraints)
        ):
            raise ValueError("有效技术结果须通过各项求解约束。")
        return self


class AdjustmentResult(OpeningFields):
    contract: Literal["wealth-os.adjustment-result/v1"] = "wealth-os.adjustment-result/v1"
    input_hash: Digest
    alternatives: Annotated[list[AdjustmentAlternative], Field(min_length=2, max_length=2)]


def validate_adjustment_result(value: object, inputs: AdjustmentInput) -> AdjustmentResult:
    result = AdjustmentResult.model_validate(value)
    if result.input_hash != "sha256:" + content_hash(inputs.model_dump(mode="json")):
        raise ValueError("候选结果与冻结输入不一致。")
    if [row.scenario for row in result.alternatives] != ["minimum_variance", "limited_turnover"]:
        raise ValueError("候选结果须覆盖两个固定方案。")
    for row in result.alternatives:
        if row.native is not None and set(row.native.weights) != set(inputs.weights):
            raise ValueError("候选目标须覆盖全部冻结资产。")
    return result


class AdjustmentProposalSummary(OpeningFields):
    id: Id
    risk_id: Id
    valuation_id: Id
    run_id: Id
    created_at: datetime


class AdjustmentProposalList(OpeningFields):
    items: list[AdjustmentProposalSummary]
    next_cursor: Id | None = None


class AdjustmentProposalRead(AdjustmentProposalSummary):
    evidence: AdjustmentEvidence
    policy: AdjustmentPolicy
    input_hash: Digest
    source_identity: Digest
    run_status: ProgramRunStatus
    result_hash: Digest | None = None
    result: AdjustmentResult | None = None
    eligibility: Literal["current", "risk_unavailable", "exception_inactive"]
    volatility_blocked: list[Scenario]
