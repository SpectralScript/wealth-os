from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OptimizationExposureConstraint(BaseModel):
    code: str = Field(min_length=1, max_length=160)
    minimum: Decimal | None = Field(default=None, ge=-10, le=10)
    maximum: Decimal | None = Field(default=None, ge=-10, le=10)

    @model_validator(mode="after")
    def validate_bounds(self) -> "OptimizationExposureConstraint":
        if self.minimum is None and self.maximum is None:
            raise ValueError("约束至少需要一个下限或上限。")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("约束下限不能高于上限。")
        return self


class PortfolioOptimizationCreate(BaseModel):
    portfolio_id: str
    source_target_portfolio_id: str
    risk_snapshot_id: str
    max_turnover: Decimal = Field(default=Decimal("0.15"), gt=0, le=1)
    max_asset_weight: Decimal | None = Field(default=None, gt=0, le=1)
    l2_gamma: Decimal = Field(default=Decimal("0.10"), ge=0, le=100)
    preserve_industry_exposure: bool = False
    industry_tolerance: Decimal = Field(default=Decimal("0.05"), ge=0, le=1)
    preserve_factor_exposure: bool = False
    factor_tolerance: Decimal = Field(default=Decimal("0.10"), ge=0, le=10)
    industry_constraints: list[OptimizationExposureConstraint] = Field(
        default_factory=list,
        max_length=50,
    )
    factor_constraints: list[OptimizationExposureConstraint] = Field(
        default_factory=list,
        max_length=50,
    )
    idempotency_key: str = Field(min_length=8, max_length=120)


class PortfolioOptimizationAdoptRequest(BaseModel):
    expected_review_version: int = Field(ge=0)
    target_name: str = Field(min_length=1, max_length=160)
    reason: str = Field(min_length=5, max_length=2000)


class PortfolioOptimizationRejectRequest(BaseModel):
    expected_review_version: int = Field(ge=0)
    reason: str = Field(min_length=5, max_length=2000)


class PortfolioOptimizationRunRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    source_target_portfolio_id: str
    risk_snapshot_id: str
    investment_policy_id: str
    risk_budget_id: str
    adopted_target_portfolio_id: str | None
    as_of: date
    objective: str
    model_version: str
    solver: str
    solver_status: str
    status: str
    decision_status: str
    review_version: int
    cash_target_weight: Decimal
    max_turnover: Decimal
    max_asset_weight: Decimal
    l2_gamma: Decimal
    account_ids: list[str]
    constraints: list[dict[str, object]]
    input_snapshot: dict[str, object]
    candidate_weights: list[dict[str, object]]
    metrics: dict[str, object]
    diagnostics: dict[str, object]
    input_hash: str
    idempotency_key: str
    decision_reason: str | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
