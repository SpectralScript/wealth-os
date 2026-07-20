from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BrokerFxConversionCreate(BaseModel):
    source_currency: str = Field(pattern="^[A-Z]{3}$")
    destination_currency: str = Field(pattern="^[A-Z]{3}$")
    sell_amount: Decimal = Field(gt=0, le=Decimal("1000000000000"))
    expected_source_settled_cash: Decimal
    expected_destination_settled_cash: Decimal
    client_order_id: str = Field(min_length=8, max_length=64)

    @field_validator("destination_currency")
    @classmethod
    def currencies_must_differ(cls, value: str, info: object) -> str:
        data = getattr(info, "data", {})
        if isinstance(data, dict) and data.get("source_currency") == value:
            raise ValueError("来源币种和目标币种不能相同。")
        return value


class BrokerFxLedgerEntry(BaseModel):
    settled_cash: Decimal
    cash_balance: Decimal
    currency: str = Field(pattern="^[A-Z]{3}$")
    timestamp: datetime


class BrokerFxSubmissionRead(BaseModel):
    status: Literal["accepted", "confirmation_required"]
    broker_order_id: str | None = None
    broker_status: str | None = None
    confirmation_id: str | None = None
    confirmation_message: str | None = None
    ledger: dict[str, BrokerFxLedgerEntry]
    raw_response: dict[str, object]
    occurred_at: datetime


class BrokerFxConfirmationCreate(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=160)
    confirmed: Literal[True]


class BrokerFxExecutionRead(BaseModel):
    execution_id: str = Field(min_length=1, max_length=180)
    side: Literal["BUY", "SELL"]
    quantity: Decimal = Field(gt=0)
    price: Decimal = Field(gt=0)
    commission: Decimal = Field(ge=0)
    traded_at: datetime


class BrokerFxStatusRead(BaseModel):
    status: Literal["submitted", "filled", "settled", "canceled", "rejected"]
    broker_order_id: str
    broker_status: str
    ledger: dict[str, BrokerFxLedgerEntry]
    executions: list[BrokerFxExecutionRead]
    raw_response: dict[str, object]
    occurred_at: datetime


class FxConversionBrokerEventRead(BaseModel):
    id: str
    submission_id: str
    source_event_id: str
    event_type: str
    evidence: dict[str, object]
    occurred_at: datetime
    received_at: datetime
    applied_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class FxConversionSubmissionRead(BaseModel):
    id: str
    plan_id: str
    connection_id: str
    source_binding_id: str
    destination_binding_id: str
    external_account_id: str
    broker_type: str
    environment: str
    client_order_id: str
    reserved_source_cash: Decimal
    reservation_status: str
    status: str
    broker_order_id: str | None
    broker_status: str | None
    confirmation_id: str | None
    confirmation_message: str | None
    baseline_ledger: dict[str, object]
    latest_ledger: dict[str, object]
    execution_evidence: dict[str, object]
    error: str | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    last_checked_at: datetime | None
    settled_at: datetime | None
    reservation_released_at: datetime | None
    created_at: datetime
    updated_at: datetime
    events: list[FxConversionBrokerEventRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class FxConversionSubmissionCreate(BaseModel):
    expected_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=8, max_length=120)


class FxConversionConfirmationRequest(BaseModel):
    expected_version: int = Field(ge=1)
    confirmation_id: str = Field(min_length=1, max_length=160)
    confirmed: Literal[True]
