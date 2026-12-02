from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.instrument_market_details import MarketPriceAnalyticsRead
from app.schemas.market_structure import SectorGroupRead
from app.schemas.market_trend import MarketTrendPointRead
from app.schemas.stock_listing import StockListingBoard
from app.schemas.strategy_history import StrategyHistoryPoint

StockGroupStatus = Literal["ok", "incomplete", "empty", "unconfigured", "unavailable"]
BoardIndexWeighting = Literal["equal", "price"]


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
    next_before: date | None = None
    valid_members: int = 0
    base_level: FiniteFloat | None = None
    membership_date: date | None = None
    member_count: int | None = None
    base_date: date | None = None
    weighting: BoardIndexWeighting = "equal"
    rows: list[StockGroupPointRead] = Field(default_factory=list)
    members: list[StockGroupMemberRead] = Field(default_factory=list)
    analytics: MarketPriceAnalyticsRead | None = None
    price_history: list[StrategyHistoryPoint] = Field(default_factory=list)


class StockGroupStructureRead(BaseModel):
    status: StockGroupStatus
    trade_date: date | None = None
    reference_returns: dict[int, FiniteFloat | None] = Field(default_factory=dict)
    rank_dates: list[date] = Field(default_factory=list)
    comparison_dates: list[date] = Field(default_factory=list)
    group: SectorGroupRead
    breadth_history: dict[str, dict[date, dict[str, FiniteFloat | None]]] = Field(
        default_factory=dict
    )
