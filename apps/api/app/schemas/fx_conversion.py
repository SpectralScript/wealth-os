from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.broker_fx import FxConversionSubmissionRead


class FxConversionPlanCreate(BaseModel):
    source_account_id: str = Field(min_length=1, max_length=36)
    destination_account_id: str = Field(min_length=1, max_length=36)
    sell_amount: Decimal = Field(gt=0, le=Decimal("1000000000000"))
    pricing_date: date
    reason: str = Field(min_length=1, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class FxConversionApprovalRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=1000)


class FxConversionExecutionRequest(BaseModel):
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=120)


class FxConversionCancellationRequest(BaseModel):
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=5, max_length=1000)


class FxConversionExecutionRead(BaseModel):
    id: str
    plan_id: str
    user_id: str
    settlement_date: date
    execution_mode: str
    sell_amount: Decimal
    execution_rate: Decimal
    fee_amount: Decimal
    source_debit: Decimal
    destination_credit: Decimal
    source_cash_movement_id: str | None
    destination_cash_movement_id: str | None
    idempotency_key: str
    settlement_evidence: dict[str, object]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FxConversionPlanRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    source_account_id: str
    destination_account_id: str
    source_currency: str
    destination_currency: str
    sell_amount: Decimal
    reference_rate: Decimal
    spread_bps: Decimal
    estimated_execution_rate: Decimal
    fee_amount: Decimal
    estimated_source_debit: Decimal
    estimated_destination_credit: Decimal
    fx_rate_record_id: str
    rebalance_proposal_id: str | None
    rebalance_fx_requirement_id: str | None
    pricing_date: date
    quote_expires_at: datetime
    cost_policy_version: str
    execution_mode: str
    rate_evidence: dict[str, object]
    status: str
    review_version: int
    reason: str
    approval_reason: str | None
    cancellation_reason: str | None
    idempotency_key: str
    approved_at: datetime | None
    executed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    execution: FxConversionExecutionRead | None = None
    submission: FxConversionSubmissionRead | None = None

    model_config = ConfigDict(from_attributes=True)


class FxConversionExecutionResult(BaseModel):
    plan: FxConversionPlanRead
    execution: FxConversionExecutionRead
