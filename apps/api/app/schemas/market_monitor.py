from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_trend import MarketTrendPointRead

MarketKind = Literal["index", "stock", "fund"]
MarketSeriesStatus = Literal["ok", "delayed", "empty", "unavailable", "unconfigured"]


class MarketMonitorBar(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    open: float
    high: float
    low: float
    close: float
    previous_close: float | None
    volume: float | None
    amount: float | None = None
    trend: MarketTrendPointRead | None = None


class MarketMonitorSeries(BaseModel):
    symbol: str
    kind: MarketKind
    source: Literal["TuShare", "Wind"]
    status: MarketSeriesStatus
    rows: list[MarketMonitorBar]
    analytics: MarketPriceAnalyticsRead | None = None


class MarketHistoryPageRead(MarketMonitorSeries):
    next_before: date | None = None


class MarketBenchmarkRead(BaseModel):
    symbol: str
    name: str
    group: Literal["market", "size", "style"]
    focus: str
    source: Literal["TuShare", "Wind"]
    status: MarketSeriesStatus
    trade_date: date | None
    close: float | None
    previous_close: float | None
    recent_closes: list[float]


class MarketMonitorRead(BaseModel):
    trade_date: date | None
    checked_at: datetime
    items: list[MarketBenchmarkRead]


class EqualWeightPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    close: float
    previous_close: float
    return_ratio: float
    constituents: int
    suspended: int
    trend: MarketTrendPointRead | None = None


class MarketEqualWeightRead(BaseModel):
    start_date: date
    status: Literal["ok", "loading", "incomplete", "unconfigured"]
    pending_date: date | None
    rows: list[EqualWeightPointRead]
    analytics: MarketPriceAnalyticsRead | None = None
