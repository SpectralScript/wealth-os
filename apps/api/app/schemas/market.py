from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.domain.financial_objects import FinancialObjectRead, financial_object, instrument_kind
from app.schemas.stock_listing import StockListingBoard


class ExchangeRead(BaseModel):
    id: str
    code: str
    name: str

    model_config = ConfigDict(from_attributes=True)


class MarketReferenceRead(BaseModel):
    id: str
    code: str
    name: str
    country_code: str | None
    currency: str
    timezone: str

    model_config = ConfigDict(from_attributes=True)


class MarketRead(MarketReferenceRead):
    exchanges: list[ExchangeRead] = Field(default_factory=list)


class InstrumentRead(BaseModel):
    id: str
    symbol: str
    name: str
    instrument_type: str
    lot_size: int
    tick_size: str
    listing_status: str
    listed_on: date | None
    delisted_on: date | None
    market: MarketReferenceRead
    exchange: ExchangeRead
    listing_board: StockListingBoard | None = None

    model_config = ConfigDict(from_attributes=True)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def research_object(self) -> FinancialObjectRead:
        return financial_object(
            instrument_kind(self.instrument_type), self.market.code, self.symbol, self.name
        )


class InstrumentListResponse(BaseModel):
    items: list[InstrumentRead]
    total: int
    limit: int
    offset: int
    has_next: bool


class DailyBarRead(BaseModel):
    """市场工作流使用的标准日 K 只读模型。"""

    id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal

    model_config = ConfigDict(from_attributes=True)


class InstrumentDataFreshnessRead(BaseModel):
    latest_trade_date: date | None
    latest_provider_code: str | None
    expected_latest_trade_date: date | None
    status: str
    open_quality_issue_count: int
    worst_quality_severity: str | None
    quality_issue_types: list[str]

    model_config = ConfigDict(from_attributes=True)


class InstrumentIdentifierRead(BaseModel):
    id: str
    instrument_id: str
    identifier_type: str
    value: str
    provider_code: str
    valid_from: date
    valid_to: date | None
    known_at: datetime
    ingested_at: datetime
    is_primary: bool
    metadata: dict[str, object] = Field(validation_alias="identifier_metadata")

    model_config = ConfigDict(from_attributes=True)


class CorporateActionRead(BaseModel):
    id: str
    instrument_id: str
    action_type: str
    provider_code: str
    source_event_id: str
    source_hash: str
    ex_date: date
    record_date: date | None
    payable_date: date | None
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    status: str
    terms: dict[str, object]

    model_config = ConfigDict(from_attributes=True)


class InstrumentProfileRead(BaseModel):
    instrument: InstrumentRead
    daily_bars: list[DailyBarRead]
    data_freshness: InstrumentDataFreshnessRead
    identifiers: list[InstrumentIdentifierRead] = Field(default_factory=list)
    corporate_actions: list[CorporateActionRead] = Field(default_factory=list)


class MarketCalendarRead(BaseModel):
    id: str
    trade_date: date
    is_open: bool
    note: str | None

    model_config = ConfigDict(from_attributes=True)


class MarketSessionRead(BaseModel):
    id: str
    name: str
    start_time: time
    end_time: time
    order: int

    model_config = ConfigDict(from_attributes=True)


class MarketRuleRead(BaseModel):
    id: str
    rule_code: str
    effective_from: date
    effective_to: date | None
    rules: dict[str, object]
    exchange: ExchangeRead | None

    model_config = ConfigDict(from_attributes=True)
