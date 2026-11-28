from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_trend import MarketTrendPointRead
from app.schemas.stock_listing import StockListingBoard

StockGroupStatus = Literal["ok", "incomplete", "empty", "unconfigured", "unavailable"]


class StockSearchItemRead(BaseModel):
    symbol: str
    name: str | None


class StockSearchRead(BaseModel):
    status: Literal["ok", "unconfigured", "unavailable"]
    items: list[StockSearchItemRead] = Field(default_factory=list)


class StockGroupMemberRead(StockSearchItemRead):
    listing_board: StockListingBoard | None = None
    eligible: bool
    close: FiniteFloat | None = None
    return_ratio: FiniteFloat | None = None


class StockGroupPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    close: FiniteFloat
    return_ratio: FiniteFloat | None
    constituents: int | None
    trend: MarketTrendPointRead | None = None


class StockGroupMarketRead(BaseModel):
    status: StockGroupStatus
    trade_date: date | None = None
    valid_members: int = 0
    base_level: FiniteFloat | None = None
    rows: list[StockGroupPointRead] = Field(default_factory=list)
    members: list[StockGroupMemberRead] = Field(default_factory=list)
    analytics: MarketPriceAnalyticsRead | None = None
