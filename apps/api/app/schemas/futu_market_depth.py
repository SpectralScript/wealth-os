"""富途买卖盘与逐笔成交的只读应用契约。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.infrastructure.wealth_quant.contracts.quotes import FutuTradeSide

FutuDepthStatus = Literal[
    "ready", "unavailable", "permission", "limited", "not_loaded", "unsupported",
]


class FutuBookLevelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    price: FiniteFloat
    quantity: FiniteFloat
    order_count: int | None


class FutuOrderBookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    exchange: str
    observed_at: datetime | None
    bids: tuple[FutuBookLevelRead, ...]
    asks: tuple[FutuBookLevelRead, ...]


class FutuTickRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sequence: str
    traded_at: datetime
    price: FiniteFloat
    quantity: FiniteFloat
    amount: FiniteFloat | None
    side: FutuTradeSide
    tick_type: str | None


class FutuDepthPart[T](BaseModel):
    status: FutuDepthStatus = "not_loaded"
    source_id: str | None = None
    source_revision: int | None = None
    received_at: datetime | None = None
    rows: tuple[T, ...] = ()


class FutuMarketDepthRead(BaseModel):
    symbol: str
    time_zone: str
    market_open: bool
    refresh_at: datetime | None
    order_book: FutuDepthPart[FutuOrderBookRead]
    recent_trades: FutuDepthPart[FutuTickRead]
