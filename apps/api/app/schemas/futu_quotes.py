"""富途只读行情的宿主 API 契约。"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.infrastructure.wealth_quant.contracts.quotes import FutuAdjustment, FutuInstrumentKind
from app.schemas.market_intraday_volume_price import MinuteVolumePricePointRead
from app.schemas.market_turnover import ChartTurnoverAveragesRead
from app.schemas.market_volume_price import VolumePricePointRead


class FutuObservationMeta(BaseModel):
    source: Literal["富途开放平台"] = "富途开放平台"
    item_code: str
    converter_ref: str
    source_id: str
    source_revision: int
    received_at: datetime


class FutuSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str | None
    trade_date: date
    observed_at: datetime
    last: FiniteFloat | None
    open: FiniteFloat | None
    high: FiniteFloat | None
    low: FiniteFloat | None
    previous_close: FiniteFloat | None
    volume: int | None
    amount: FiniteFloat | None


class FutuSnapshotsRead(BaseModel):
    observation: FutuObservationMeta
    rows: list[FutuSnapshotRead]
    missing_symbols: list[str]


class FutuDailyBarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    bar_time: datetime
    open: FiniteFloat
    high: FiniteFloat
    low: FiniteFloat
    close: FiniteFloat
    previous_close: FiniteFloat | None
    volume: int | None
    amount: FiniteFloat | None
    turnover_averages: ChartTurnoverAveragesRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    volume_price: VolumePricePointRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class FutuDailyBarsRead(BaseModel):
    observation: FutuObservationMeta
    symbol: str
    adjustment: FutuAdjustment
    rows: list[FutuDailyBarRead]


class FutuMinuteAvailability(BaseModel):
    status: Literal["available", "unsupported", "source_unavailable"] = "unsupported"
    symbol: str | None = None
    time_zone: str | None = None
    kind: FutuInstrumentKind | None = None
    market_open: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    next_session_change_at: datetime | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class FutuMinuteBarRead(FutuDailyBarRead):
    received_at: datetime
    endpoint: Literal["cur_kline", "history_kline"]


class FutuMinuteChartBarRead(FutuMinuteBarRead):
    minute_of_day: int = Field(ge=0, le=1439)
    cumulative_amount: FiniteFloat | None
    cumulative_volume: FiniteFloat | None
    traded_average_price: FiniteFloat | None
    amplitude: FiniteFloat | None
    moving_averages: dict[int, FiniteFloat | None] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )


class FutuMinuteBarsRead(BaseModel):
    observation: FutuObservationMeta
    symbol: str
    trade_date: date | None
    time_zone: str
    adjustment: FutuAdjustment
    adjustment_anchor: date | None
    rows: list[FutuMinuteChartBarRead]
    next_before: date | None
    refresh_at: datetime | None
    market_open: bool
    delayed: bool = False
    live_permission_denied: bool = False


class FutuMinuteVolumeAverageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    minute: int = Field(ge=0, le=1439)
    sample_count: int = Field(ge=0)
    average_cumulative_volume: FiniteFloat | None
    previous_cumulative_volume: FiniteFloat | None
    change_vs_previous: FiniteFloat | None
    change_vs_ma5: FiniteFloat | None
    ma5_change_percentile: FiniteFloat | None = Field(ge=0, le=1)
    percentile_sample_count: int = Field(ge=0)


class FutuMinuteVolumeBaselineRead(BaseModel):
    source_id: str
    source_revision: int
    trade_date: date
    lookback: int
    minimum_samples: int
    percentile_lookback: int
    previous_trade_date: date | None
    sampled_dates: list[date]
    points: list[FutuMinuteVolumeAverageRead]
    intraday_volume_price: dict[int, MinuteVolumePricePointRead] = Field(default_factory=dict)
    delayed: bool = False
    loading_history: bool = False
