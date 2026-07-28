from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class TargetPositionInput(BaseModel):
    market: str = Field(min_length=1, max_length=16)
    symbol: str = Field(min_length=1, max_length=40)
    target_weight: Decimal = Field(gt=0, le=1)
    rationale: str | None = Field(default=None, max_length=1000)


class TargetPortfolioCreate(BaseModel):
    portfolio_id: str
    name: str = Field(min_length=1, max_length=160)
    as_of: date
    source_type: str = Field(default="manual", min_length=1, max_length=80)
    source_id: str | None = Field(default=None, max_length=80)
    cash_target_weight: Decimal = Field(default=Decimal("0.05"), ge=0, le=1)
    rationale: str | None = Field(default=None, max_length=2000)
    positions: list[TargetPositionInput] = Field(min_length=1, max_length=200)


class StrategySleevePositionInput(BaseModel):
    market: str = Field(min_length=1, max_length=16)
    symbol: str = Field(min_length=1, max_length=40)
    instrument_weight: Decimal = Field(gt=0, le=1)
    rationale: str | None = Field(default=None, max_length=1000)


class StrategySleeveInput(BaseModel):
    strategy_version_id: str
    strategy_run_id: str | None = None
    allocation_weight: Decimal = Field(gt=0, le=1)
    positions: list[StrategySleevePositionInput] = Field(min_length=1, max_length=200)


class MultiStrategyTargetCreate(BaseModel):
    portfolio_id: str
    name: str = Field(min_length=1, max_length=160)
    as_of: date
    cash_target_weight: Decimal = Field(default=Decimal("0.05"), ge=0, le=1)
    rationale: str | None = Field(default=None, max_length=2000)
    sleeves: list[StrategySleeveInput] = Field(min_length=2, max_length=20)


class TargetStrategyContributionRead(BaseModel):
    id: str
    target_portfolio_id: str
    target_position_id: str
    strategy_id: str
    strategy_version_id: str
    strategy_run_id: str | None
    strategy_code: str
    strategy_version: str
    sleeve_weight: Decimal
    instrument_weight: Decimal
    contribution_weight: Decimal
    rationale: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TargetPositionFactorExposureRead(BaseModel):
    id: str
    target_position_id: str
    factor_exposure_record_id: str
    factor_code: str
    model_code: str
    exposure: Decimal
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TargetPositionRead(BaseModel):
    id: str
    target_portfolio_id: str
    instrument_id: str
    market: str
    symbol: str
    currency: str | None
    industry: str | None
    industry_classification_scheme: str | None
    industry_classification_record_id: str | None
    industry_exposures: dict[str, object]
    industry_lookthrough: dict[str, object]
    target_weight: Decimal
    rationale: str | None
    strategy_contributions: list[TargetStrategyContributionRead]
    factor_exposures: list[TargetPositionFactorExposureRead]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TargetPortfolioRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    investment_policy_id: str | None
    risk_budget_id: str | None
    name: str
    version: int
    as_of: date
    status: str
    source_type: str
    source_id: str | None
    cash_target_weight: Decimal
    rationale: str | None
    input_snapshot: dict[str, object]
    positions: list[TargetPositionRead]
    strategy_contributions: list[TargetStrategyContributionRead]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RebalanceCalculateRequest(BaseModel):
    account_id: str | None = None
    account_ids: list[str] = Field(default_factory=list, max_length=20)
    dataset_snapshot_id: str | None = Field(default=None, max_length=36)
    min_trade_weight: Decimal = Field(default=Decimal("0.01"), ge=0, le=1)
    expires_in_days: int = Field(default=7, ge=1, le=30)


class RebalanceApproveRequest(BaseModel):
    expected_review_version: int = Field(ge=0)
    note: str | None = Field(default=None, max_length=2000)


class RebalanceBatchApproveItem(BaseModel):
    proposal_id: str
    expected_review_version: int = Field(ge=0)
    note: str | None = Field(default=None, max_length=2000)


class RebalanceBatchApproveRequest(BaseModel):
    items: list[RebalanceBatchApproveItem] = Field(min_length=1, max_length=20)


class RebalanceRejectRequest(BaseModel):
    expected_review_version: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=2000)


class RebalanceFxPlanCreateRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class RebalanceLegAdjustmentInput(BaseModel):
    leg_id: str
    suggested_quantity: Decimal = Field(ge=0)


class RebalanceAdjustRequest(BaseModel):
    expected_review_version: int = Field(ge=0)
    reason: str = Field(min_length=1, max_length=2000)
    legs: list[RebalanceLegAdjustmentInput] = Field(min_length=1, max_length=200)


class RebalanceLegRead(BaseModel):
    id: str
    proposal_id: str
    account_id: str
    instrument_id: str
    order_plan_id: str | None
    market: str
    symbol: str
    currency: str
    fx_rate: Decimal
    side: str
    status: str
    current_quantity: Decimal
    available_quantity: Decimal
    recommended_quantity: Decimal
    suggested_quantity: Decimal
    recommendation_status: str
    recommendation_reason: str | None
    current_weight: Decimal
    target_weight: Decimal
    reference_price: Decimal
    current_value: Decimal
    target_value: Decimal
    delta_value: Decimal
    estimated_amount: Decimal
    estimated_execution_price: Decimal
    estimated_fee: Decimal
    estimated_fee_breakdown: list[dict[str, object]]
    estimated_slippage: Decimal
    estimated_net_cash_effect: Decimal
    execution_constraints: dict[str, object]
    lot_size: int
    reason: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RebalanceAdjustmentRead(BaseModel):
    id: str
    proposal_id: str
    version: int
    reason: str
    changes: list[dict[str, object]]
    created_by_user_id: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RebalanceFxRequirementRead(BaseModel):
    id: str
    proposal_id: str
    source_account_id: str
    destination_account_id: str
    source_currency: str
    destination_currency: str
    required_destination_amount: Decimal
    estimated_source_sell_amount: Decimal
    reference_rate: Decimal
    fx_rate_record_id: str
    status: str
    fx_conversion_plan_id: str | None
    evidence: dict[str, object]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RebalanceProposalRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    account_id: str
    account_ids: list[str]
    target_portfolio_id: str
    investment_policy_id: str | None
    risk_budget_id: str | None
    dataset_snapshot_id: str | None
    dataset_release_id: str | None
    dataset_read_mode: str
    dataset_query_summary: dict[str, object]
    market_state_dataset_refs: dict[str, object]
    as_of: date
    base_currency: str
    status: str
    review_version: int
    generation: int
    min_trade_weight: Decimal
    total_equity: Decimal
    available_cash: Decimal
    gross_buy_amount: Decimal
    gross_sell_amount: Decimal
    estimated_fee_amount: Decimal
    estimated_slippage_amount: Decimal
    estimated_net_cash_change: Decimal
    current_stress_loss: Decimal
    target_stress_loss: Decimal
    max_position_stress_contribution: Decimal
    estimated_turnover: Decimal
    blocking_reason: str | None
    approval_note: str | None
    rejection_reason: str | None
    input_hash: str
    input_snapshot: dict[str, object]
    expires_at: datetime
    approved_at: datetime | None
    rejected_at: datetime | None
    converted_at: datetime | None
    legs: list[RebalanceLegRead]
    adjustments: list[RebalanceAdjustmentRead]
    fx_requirements: list[RebalanceFxRequirementRead]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
