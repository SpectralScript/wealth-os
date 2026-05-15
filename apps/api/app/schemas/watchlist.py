from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120, description="Watchlist name.")
    description: str | None = Field(default=None, description="Optional watchlist description.")


class WatchlistItemCreate(BaseModel):
    market: str = Field(min_length=1, max_length=16, description="Market code.")
    symbol: str = Field(min_length=1, max_length=40, description="Instrument symbol.")
    note: str | None = Field(default=None, description="Optional user note.")
    priority: int = Field(default=0, ge=0, le=10, description="User-defined priority.")
    target_price: Decimal | None = Field(default=None, description="Optional target price.")
    stop_loss_price: Decimal | None = Field(default=None, description="Optional stop-loss price.")


class WatchlistItemRead(BaseModel):
    id: str
    market: str
    symbol: str
    note: str | None
    priority: int
    target_price: Decimal | None
    stop_loss_price: Decimal | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WatchlistRead(BaseModel):
    id: str
    name: str
    description: str | None
    items: list[WatchlistItemRead]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
