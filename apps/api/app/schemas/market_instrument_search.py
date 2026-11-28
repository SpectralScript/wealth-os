from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.market_monitor import MarketKind
from app.schemas.stock_listing import StockListingBoard

InstrumentSearchScope = Literal["all", "stock", "index", "fund"]


class MarketInstrumentMatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: MarketKind
    symbol: str
    name: str
    category: str | None = None
    listing_board: StockListingBoard | None = None


class MarketInstrumentSearchRead(BaseModel):
    status: Literal["ok", "partial", "unconfigured", "unavailable"]
    items: list[MarketInstrumentMatchRead]
