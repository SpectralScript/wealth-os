from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.market import CorporateActionRead


class CorporateActionLotAllocationRead(BaseModel):
    id: str
    position_lot_id: str
    quantity_delta: Decimal
    before_original_quantity: Decimal
    after_original_quantity: Decimal
    before_remaining_quantity: Decimal
    after_remaining_quantity: Decimal
    before_unit_cost: Decimal
    after_unit_cost: Decimal
    cost_basis_released: Decimal
    cash_proceeds: Decimal
    realized_pnl: Decimal
    evidence: dict[str, object]

    model_config = ConfigDict(from_attributes=True)


class CorporateActionLedgerEventRead(BaseModel):
    id: str
    event_type: str
    effective_date: date
    quantity_delta: Decimal
    cash_delta: Decimal
    input_hash: str
    evidence: dict[str, object]
    applied_at: datetime | None
    created_at: datetime
    lot_allocations: list[CorporateActionLotAllocationRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class CorporateActionBrokerSettlementRead(BaseModel):
    id: str
    statement_import_id: str
    statement_entry_id: str
    broker_type: str
    external_event_id: str
    settlement_date: date
    currency: str
    actual_gross_cash: Decimal
    actual_tax: Decimal
    actual_cash_in_lieu: Decimal
    actual_net_cash: Decimal
    actual_share_quantity: Decimal
    match_status: str
    review_status: str
    review_version: int
    differences: list[dict[str, object]]
    evidence: dict[str, object]
    materialized_cash_movement_id: str | None
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CorporateActionEntitlementRead(BaseModel):
    id: str
    portfolio_id: str
    account_id: str
    corporate_action_id: str
    instrument_id: str
    provider_code: str
    source_event_id: str
    source_hash: str
    action_type: str
    record_date: date
    ex_date: date
    payable_date: date | None
    share_delivery_date: date | None
    currency: str
    execution_mode: str
    status: str
    quantity_basis: Decimal
    gross_cash_amount: Decimal
    estimated_tax_amount: Decimal
    net_cash_amount: Decimal
    share_quantity: Decimal
    price_adjustment_policy: str
    input_hash: str
    terms: dict[str, object]
    evidence: dict[str, object]
    accrued_at: datetime | None
    settled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    events: list[CorporateActionLedgerEventRead] = Field(default_factory=list)
    broker_settlements: list[CorporateActionBrokerSettlementRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class CorporateActionProcessRequest(BaseModel):
    as_of: date


def _source_reference(value: str) -> str:
    normalized = value.strip()
    parsed = urlsplit(normalized)
    if (
        parsed.scheme.lower() != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("权威来源必须是无凭证信息的 HTTPS 地址。")
    return normalized


def _source_published_at(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("权威来源发布时间必须包含时区。")
    return value


_SourceText = Annotated[str, Field(min_length=2, max_length=160), AfterValidator(str.strip)]
_SourceReference = Annotated[
    str, Field(min_length=8, max_length=2000), AfterValidator(_source_reference)
]
_SourcePublishedAt = Annotated[datetime, AfterValidator(_source_published_at)]


class CorporateActionSymbolChangeCreate(BaseModel):
    market: str = Field(min_length=1, max_length=16)
    current_symbol: str = Field(min_length=1, max_length=40)
    new_symbol: str = Field(min_length=1, max_length=40)
    effective_date: date
    source_authority: _SourceText
    source_document_id: _SourceText
    source_reference: _SourceReference
    source_published_at: _SourcePublishedAt
    confirm_authoritative_terms: Literal[True]

    @field_validator("market", "current_symbol", "new_symbol")
    @classmethod
    def normalize_identifier(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def validate_symbols(self) -> "CorporateActionSymbolChangeCreate":
        if self.current_symbol == self.new_symbol:
            raise ValueError("新旧证券代码不能相同。")
        return self


class InstrumentLifecycleEventApplicationRead(BaseModel):
    id: str
    corporate_action_id: str
    instrument_id: str
    event_type: str
    effective_date: date
    status: str
    input_hash: str
    attempt_count: int
    last_error: str | None
    evidence: dict[str, object]
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime
    corporate_action: CorporateActionRead

    model_config = ConfigDict(from_attributes=True)


class InstrumentLifecycleProcessRequest(BaseModel):
    as_of: date


class CorporateActionTerminalSettlementCreate(BaseModel):
    market: str = Field(min_length=1, max_length=16)
    symbol: str = Field(min_length=1, max_length=40)
    action_reason: Literal[
        "cash_merger",
        "compulsory_redemption",
        "delisting_cash_settlement",
    ]
    record_date: date
    effective_date: date
    settlement_date: date
    currency: str = Field(min_length=3, max_length=8)
    gross_cash_per_share: Decimal = Field(gt=0, max_digits=24, decimal_places=8)
    net_cash_per_share: Decimal = Field(ge=0, max_digits=24, decimal_places=8)
    source_authority: _SourceText
    source_document_id: _SourceText
    source_reference: _SourceReference
    source_published_at: _SourcePublishedAt
    confirm_authoritative_terms: Literal[True]

    @field_validator("market", "symbol", "currency")
    @classmethod
    def normalize_identifier(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def validate_terms(self) -> "CorporateActionTerminalSettlementCreate":
        if self.net_cash_per_share > self.gross_cash_per_share:
            raise ValueError("税后每股现金不能高于税前每股现金。")
        if not (self.record_date <= self.effective_date <= self.settlement_date):
            raise ValueError("必须满足登记日不晚于生效日，且生效日不晚于结算日。")
        return self


class CorporateActionBrokerSettlementResolve(BaseModel):
    expected_review_version: int = Field(ge=0)
    resolution: Literal["accepted_actual", "broker_correction_pending"]
    reason: str = Field(min_length=10, max_length=2000)
