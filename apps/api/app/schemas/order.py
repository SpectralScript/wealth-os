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


class OrderPlanApproveRequest(BaseModel):
    account_id: str
    idempotency_key: str = Field(min_length=1, max_length=120)
    warn_reason: str | None = None
    broker_type: SubmitBrokerType = "simulated"
    environment: SubmitEnvironment = "sandbox"


class OrderPlanRejectRequest(BaseModel):
    reason: str = Field(min_length=1)


class OrderPlanRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    source_type: str
    source_id: str | None
    market: str
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    limit_price: Decimal | None
    estimated_amount: Decimal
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
    client_order_id: str
    idempotency_key: str
    market: str
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    limit_price: Decimal | None
    status: str
    submitted_at: datetime | None
    filled_at: datetime | None
    canceled_at: datetime | None
    rejection_reason: str | None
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
    market: str
    symbol: str
    side: str
    quantity: Decimal
    price: Decimal
    amount: Decimal
    fee: Decimal
    currency: str
    traded_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
