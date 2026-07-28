from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.time import now_china
from app.schemas.datahub import DataJobRead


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


class AdjustmentFactorRead(BaseModel):
    id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    adj_factor: Decimal
    source_hash: str
    known_at: datetime
    ingested_at: datetime
    provider: DataProviderRead

    model_config = ConfigDict(from_attributes=True)


class AdjustedDailyBarRead(BaseModel):
    id: str
    instrument_id: str | None
    market: str
    symbol: str
    trade_date: date
    mode: Literal["raw", "qfq", "hfq"]
    raw_open: Decimal
    raw_high: Decimal
    raw_low: Decimal
    raw_close: Decimal
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal
    adjustment_factor: Decimal | None
    anchor_factor: Decimal | None
    factor_record_id: str | None
    factor_provider_code: str | None
    factor_known_at: datetime | None
    factor_snapshot_id: str | None
    factor_release_id: str | None
    factor_read_mode: Literal[
        "not_applicable",
        "legacy_hot_projection",
        "dataset_snapshot",
    ]
    factor_dual_read_status: Literal["not_applicable", "matched"]
    policy_version: str


class FxRateCreate(BaseModel):
    provider_code: str = Field(default="manual_fx", min_length=1, max_length=80)
    base_currency: str = Field(min_length=3, max_length=8, pattern="^[A-Z]+$")
    quote_currency: str = Field(min_length=3, max_length=8, pattern="^[A-Z]+$")
    rate_date: date
    rate: Decimal = Field(gt=0)
    known_at: datetime
    source_reference: str | None = Field(default=None, max_length=500)


class FxRateRead(BaseModel):
    id: str
    provider_id: str
    base_currency: str
    quote_currency: str
    rate_date: date
    rate: Decimal
    source_reference: str | None
    source_hash: str
    known_at: datetime
    ingested_at: datetime
    created_at: datetime
    provider: DataProviderRead

    model_config = ConfigDict(from_attributes=True)


class FxRateSyncRequest(BaseModel):
    start: date
    end: date
    pairs: list[str] = Field(
        default_factory=lambda: ["USD/CNY", "USD/HKD", "HKD/CNY"],
        min_length=1,
        max_length=3,
    )

    @model_validator(mode="after")
    def validate_window_and_pairs(self) -> "FxRateSyncRequest":
        if self.start > self.end:
            raise ValueError("FX 同步开始日期不能晚于结束日期。")
        if (self.end - self.start).days > 3653:
            raise ValueError("单次 FX 同步范围不能超过 10 年。")
        if self.end > now_china().date():
            raise ValueError("FX 同步结束日期不能晚于今天。")
        normalized_pairs = list(dict.fromkeys(pair.strip().upper() for pair in self.pairs))
        supported = {"USD/CNY", "USD/HKD", "HKD/CNY"}
        unsupported = [pair for pair in normalized_pairs if pair not in supported]
        if unsupported:
            raise ValueError(f"暂不支持 FX 币种对：{', '.join(unsupported)}。")
        self.pairs = normalized_pairs
        return self


class FxRateSyncRead(BaseModel):
    job: DataJobRead
    records_fetched: int
    records_inserted: int
    records_reused: int
    quality_issue_count: int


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
