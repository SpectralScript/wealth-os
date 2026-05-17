from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.market_data import DailyBarRead


class ExchangeRead(BaseModel):
    id: str
    code: str
    name: str

    model_config = ConfigDict(from_attributes=True)


class MarketReferenceRead(BaseModel):
    id: str
    code: str
    name: str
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
    market: MarketReferenceRead
    exchange: ExchangeRead

    model_config = ConfigDict(from_attributes=True)


class InstrumentListResponse(BaseModel):
    items: list[InstrumentRead]
    total: int
    limit: int
    offset: int
    has_next: bool


class InstrumentDataFreshnessRead(BaseModel):
    latest_trade_date: date | None
    latest_provider_code: str | None
    expected_latest_trade_date: date | None
    status: str
    open_quality_issue_count: int
    worst_quality_severity: str | None
    quality_issue_types: list[str]

    model_config = ConfigDict(from_attributes=True)


class InstrumentProfileRead(BaseModel):
    instrument: InstrumentRead
    daily_bars: list[DailyBarRead]
    data_freshness: InstrumentDataFreshnessRead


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
