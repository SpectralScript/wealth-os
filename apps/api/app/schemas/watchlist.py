from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120, description="自选股列表名称。")
    description: str | None = Field(default=None, description="可选的自选股列表说明。")


class WatchlistItemCreate(BaseModel):
    market: str = Field(min_length=1, max_length=16, description="市场代码。")
    symbol: str = Field(min_length=1, max_length=40, description="证券代码。")
    note: str | None = Field(default=None, description="可选的用户备注。")
    priority: int = Field(default=0, ge=0, le=10, description="用户自定义优先级。")
    target_price: Decimal | None = Field(default=None, description="可选的目标价。")
    stop_loss_price: Decimal | None = Field(default=None, description="可选的止损价。")


class WatchlistItemUpdate(BaseModel):
    note: str | None = Field(default=None, description="可选的用户备注。")
    priority: int = Field(default=0, ge=0, le=10, description="用户自定义优先级。")
    target_price: Decimal | None = Field(default=None, description="可选的目标价。")
    stop_loss_price: Decimal | None = Field(default=None, description="可选的止损价。")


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
