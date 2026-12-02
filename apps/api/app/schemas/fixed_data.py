"""固定版本浏览的有界 HTTP 契约。"""

from datetime import date, datetime
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
)

from app.schemas.data_platform import DataPlatformReadModel, SourceApiFieldRead
from app.schemas.market_candle_patterns import CandlePatternTagRead
from app.schemas.market_price_structure import PriceStructurePointRead
from app.schemas.market_trend import MarketTrendPointRead
from app.schemas.market_trend_stages import TrendStageMarkRead
from app.schemas.market_turnover import ChartTurnoverAveragesRead
from app.schemas.market_volume_price import VolumePricePointRead


class FixedDataReferenceRead(DataPlatformReadModel):
    id: str
    item_code: str
    version_id: str
    label: str
    shared: bool
    registered_at: datetime
    prepared_assets: list[str] | None = None


class FixedDataPageRead(BaseModel):
    items: list[FixedDataReferenceRead]
    next_cursor: str | None


class FixedDataVersionRead(BaseModel):
    reference: FixedDataReferenceRead
    version_id: str
    data_name: str
    kind: str
    schema_hash: str
    history_mode: str
    fields: list[SourceApiFieldRead]
    primary_key: list[str]
    business_time_fields: list[str]
    known_at_field: str
    business_time_start: str | None
    business_time_end: str | None
    physical_rows: int
    encoded_bytes: int
    partition_count: int
    upstream_versions: list[str]
    source_names: list[str]
    recipe_hash: str
    source_identity: str


class FixedDataPreviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    range_field: str = Field(min_length=1, max_length=100)
    range_start: date
    range_end: date
    columns: list[str] = Field(min_length=1, max_length=16)
    revision_view: Literal["latest_within_version", "physical_history", "point_in_time"] = (
        "latest_within_version"
    )
    symbol_field: str | None = Field(default=None, max_length=100)
    symbols: list[str] = Field(default_factory=list, max_length=20)
    as_of: datetime | None = None
    limit: int = Field(default=20, ge=1, le=50)
    cursor: str | None = Field(default=None, max_length=2048)


class FixedDataPreviewRead(BaseModel):
    version_id: str
    query_hash: str
    columns: list[str]
    rows: list[dict[str, StrictStr | StrictInt | StrictFloat | StrictBool | None]]
    total_rows: int
    offset: int
    next_cursor: str | None
    scanned_rows: int
    scanned_partitions: int
    source_identity: str


class MarketChartRowRead(BaseModel):
    trade_date: date
    open: FiniteFloat | None
    high: FiniteFloat | None
    low: FiniteFloat | None
    close: FiniteFloat | None
    volume: FiniteFloat | None
    amount: FiniteFloat | None
    turnover_averages: ChartTurnoverAveragesRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    volume_price: VolumePricePointRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    sma_5: FiniteFloat | None
    sma_20: FiniteFloat | None
    rsi_20: FiniteFloat | None
    price_momentum_5: FiniteFloat | None
    trend: MarketTrendPointRead | None = None
    candle_patterns: tuple[CandlePatternTagRead, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    trend_stages: tuple[TrendStageMarkRead, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    price_structure: PriceStructurePointRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class MarketChartRead(BaseModel):
    reference: FixedDataReferenceRead
    query_hash: str
    symbol: str
    rows: list[MarketChartRowRead]


class MarketChartHistoryRead(MarketChartRead):
    next_before: date | None = None
