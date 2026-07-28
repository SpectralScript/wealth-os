from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

OrderSide = Literal["buy", "sell"]
OrderType = Literal["limit", "market"]
SubmitBrokerType = Literal["simulated", "paper"]
SubmitEnvironment = Literal["sandbox", "production"]


class OrderPlanCreate(BaseModel):
    portfolio_id: str
    source_type: str = "manual"
    source_id: str | None = None
    market: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal = Field(gt=0)
    limit_price: Decimal | None = None


class OrderPlanRiskCheckRequest(BaseModel):
    trade_date: date
    dataset_snapshot_id: str | None = Field(default=None, max_length=36)


class OrderPlanApproveRequest(BaseModel):
    account_id: str
    idempotency_key: str = Field(min_length=1, max_length=120)
    warn_reason: str | None = None
    broker_type: SubmitBrokerType = "simulated"
    environment: SubmitEnvironment = "sandbox"


class OrderPlanRejectRequest(BaseModel):
    reason: str = Field(min_length=1)


class OrderCancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


class SimulatedFillRequest(BaseModel):
    quantity: Decimal | None = Field(default=None, gt=0)


class OrderPlanRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    planned_account_id: str | None
    source_type: str
    source_id: str | None
    instrument_id: str | None
    dataset_snapshot_id: str | None
    dataset_release_id: str | None
    dataset_read_mode: str
    dataset_query_summary: dict[str, object]
    market_state_dataset_refs: dict[str, object]
    market: str
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    limit_price: Decimal | None
    estimated_amount: Decimal
    cost_model_version: str
    cost_profile: dict[str, object]
    ownership_allocation: list[dict[str, object]]
    estimated_execution_price: Decimal
    estimated_gross_amount: Decimal
    estimated_commission: Decimal
    estimated_tax: Decimal
    estimated_fee: Decimal
    estimated_fee_breakdown: list[dict[str, object]]
    estimated_slippage: Decimal
    estimated_net_cash_effect: Decimal
    status: str
    risk_status: str
    risk_result_id: str | None
    warn_reason: str | None
    submitted_at: datetime | None
    approved_at: datetime | None
    rejected_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    account_id: str
    order_plan_id: str
    broker_type: str
    environment: str
    client_order_id: str
    idempotency_key: str
    broker_order_id: str | None
    broker_status: str | None
    broker_last_event_at: datetime | None
    instrument_id: str | None
    market: str
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    filled_quantity: Decimal
    remaining_quantity: Decimal
    average_fill_price: Decimal
    limit_price: Decimal | None
    status: str
    reserved_cash: Decimal
    reserved_quantity: Decimal
    reservation_status: str
    reserved_at: datetime | None
    reservation_released_at: datetime | None
    submitted_at: datetime | None
    filled_at: datetime | None
    canceled_at: datetime | None
    cancel_requested_at: datetime | None
    cancel_request_reason: str | None
    broker_cancel_request_id: str | None
    rejection_reason: str | None
    submission_market_snapshot: dict[str, object]
    submission_checked_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TradeRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    account_id: str
    order_id: str
    order_plan_id: str
    source_type: str
    source_id: str | None
    broker_type: str
    execution_id: str
    instrument_id: str | None
    market: str
    symbol: str
    side: str
    quantity: Decimal
    reference_price: Decimal
    price: Decimal
    amount: Decimal
    gross_amount: Decimal
    commission: Decimal
    tax: Decimal
    fee: Decimal
    fee_breakdown: list[dict[str, object]]
    slippage: Decimal
    net_cash_effect: Decimal
    cost_model_version: str
    currency: str
    traded_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
