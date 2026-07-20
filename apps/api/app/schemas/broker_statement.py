from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BrokerStatementImportCreate(BaseModel):
    portfolio_id: str
    account_id: str
    broker_type: str = Field(min_length=1, max_length=40)
    environment: str = Field(default="historical_import", min_length=1, max_length=40)
    external_account_id: str | None = Field(default=None, max_length=160)
    source_format: Literal["wealthquant-broker-history-csv-v1"] = (
        "wealthquant-broker-history-csv-v1"
    )
    source_file_name: str = Field(min_length=1, max_length=255)
    csv_content: str = Field(min_length=1, max_length=2_000_000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class IbkrFlexCorporateActionImportCreate(BaseModel):
    portfolio_id: str
    account_id: str
    market: str = Field(min_length=1, max_length=24)
    environment: Literal["paper", "live", "historical_import"] = "paper"
    external_account_id: str | None = Field(default=None, max_length=160)
    entitlement_id: str | None = Field(default=None, max_length=36)
    content_format: Literal["xml", "csv"]
    source_file_name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=2_000_000)
    idempotency_key: str = Field(min_length=8, max_length=120)


class FutuOpenDCashFlowPreviewCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2_000_000)


class FutuOpenDCashFlowPreviewRowRead(BaseModel):
    row_number: int
    cashflow_id: str
    clearing_date: date
    settlement_date: date
    currency: str
    cashflow_type: str
    cashflow_direction: str
    cashflow_amount: Decimal
    cashflow_remark: str


class FutuOpenDCashFlowPreviewRead(BaseModel):
    adapter_version: str
    source_sha256: str
    source_row_count: int
    rows: list[FutuOpenDCashFlowPreviewRowRead]


class FutuOpenDCashDividendImportCreate(BaseModel):
    portfolio_id: str
    account_id: str
    environment: Literal["live", "historical_import"] = "historical_import"
    external_account_id: str = Field(min_length=1, max_length=160)
    entitlement_id: str = Field(min_length=36, max_length=36)
    source_file_name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=2_000_000)
    gross_cashflow_ids: list[str] = Field(min_length=1, max_length=100)
    tax_cashflow_ids: list[str] = Field(default_factory=list, max_length=100)
    idempotency_key: str = Field(min_length=8, max_length=120)


class BrokerStatementImportDecision(BaseModel):
    expected_review_version: int = Field(ge=0)
    reason: str = Field(min_length=10, max_length=2000)


class BrokerStatementEntryRead(BaseModel):
    id: str
    row_number: int
    record_type: str
    record_date: date
    source_row_hash: str
    raw_data: dict[str, object]
    normalized_data: dict[str, object]
    findings: list[dict[str, object]]
    materialized_order_plan_id: str | None
    materialized_order_id: str | None
    materialized_trade_id: str | None
    materialized_cash_movement_id: str | None
    materialized_corporate_action_settlement_id: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerStatementImportRead(BaseModel):
    id: str
    user_id: str
    portfolio_id: str
    account_id: str
    broker_type: str
    environment: str
    external_account_id: str | None
    source_format: str
    source_file_name: str
    source_sha256: str
    idempotency_key: str
    status: str
    review_version: int
    period_start: date | None
    period_end: date | None
    currency: str
    row_count: int
    snapshot_count: int
    trade_count: int
    cash_flow_count: int
    corporate_action_count: int
    summary: dict[str, object]
    findings: list[dict[str, object]]
    applied_snapshot_ids: list[str]
    decision_reason: str | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrokerStatementImportDetailRead(BrokerStatementImportRead):
    entries: list[BrokerStatementEntryRead]


class BrokerStatementTemplateRead(BaseModel):
    source_format: str
    file_name: str
    csv_content: str
    instructions: list[str]
