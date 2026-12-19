from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.market_monitor import MarketKind
from app.schemas.market_structure import BoardIndexRead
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


class MarketListingBoardRead(MarketInstrumentSearchRead):
    catalog_date: date | None = None
    source: Literal["TuShare"] = "TuShare"
    source_id: str | None = None
    source_revision: int | None = None
    total: int = 0
    board_index: BoardIndexRead | None = None


class RegisteredStockNameRead(BaseModel):
    market: str
    exchange: str
    symbol: str
    name: str


class SecurityNameDirectoryRead(BaseModel):
    """仅用于识别证券，目录简称不表示历史时点名称。"""

    status: Literal["ok", "partial", "unconfigured", "unavailable"]
    source_id: str | None = None
    source_revision: int | None = None
    stock_date: date | None = None
    fund_date: date | None = None
    names: dict[str, str]
    fund_symbols: list[str] = Field(default_factory=list)
