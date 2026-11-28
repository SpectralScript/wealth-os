from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.schemas.stock_listing import StockListingBoard

StockBoardSection = Literal["quotes", "disclosures"]
StockBoardStatus = Literal["ok", "pending", "unconfigured", "unavailable", "out_of_range"]


class StockRankRowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str | None
    listing_board: StockListingBoard | None = None
    close: FiniteFloat | None
    change: FiniteFloat | None
    amount_cny: FiniteFloat | None = None
    limit_band: Literal["5", "10", "20", "30"] | None = None
    one_price: bool | None = None
    net_amount_cny: FiniteFloat | None = None
    reason: str | None = None


class StockQuoteBoardsRead(BaseModel):
    limit_up: list[StockRankRowRead] | None
    limit_down: list[StockRankRowRead] | None
    moves: list[StockRankRowRead]
    turnover: list[StockRankRowRead] | None
    unverified_limits: int = 0
    move_threshold: FiniteFloat
    move_size: int
    turnover_size: int


class MarketStockBoardRead(BaseModel):
    status: StockBoardStatus
    trading_days: list[date]
    source: Literal["TuShare"] = "TuShare"
    trade_date: date | None = None
    quotes: StockQuoteBoardsRead | None = None
    disclosures: list[StockRankRowRead] | None = None
