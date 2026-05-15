from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DataProviderRead(BaseModel):
    id: str
    code: str
    name: str
    provider_type: str
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class IngestionJobRead(BaseModel):
    id: str
    job_type: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    source_path: str | None
    message: str | None
    provider: DataProviderRead

    model_config = ConfigDict(from_attributes=True)


class DailyBarRead(BaseModel):
    id: str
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


class DataQualityResultRead(BaseModel):
    id: str
    market: str | None
    symbol: str | None
    trade_date: date | None
    check_code: str
    severity: str
    message: str
    details: dict[str, object]
    job: IngestionJobRead

    model_config = ConfigDict(from_attributes=True)
