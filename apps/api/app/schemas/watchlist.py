from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.time import ensure_china_timezone
from app.domain.watchlist_limits import MAX_STOCK_GROUP_SIZE as MAX_STOCK_GROUP_SIZE

WatchlistName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
StockSymbol = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ|BJ)$")]
FavoriteName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
MarketFavoriteKind = Literal[
    "fund", "index", "market-board", "industry", "theme", "stock-group", "equal-weight"
]


class MarketFavoriteCreate(BaseModel):
    name: FavoriteName


class MarketFavoriteRead(BaseModel):
    kind: MarketFavoriteKind
    symbol: str
    name: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        return ensure_china_timezone(value)


class WatchlistCreate(BaseModel):
    name: WatchlistName
    description: str | None = Field(default=None, description="可选的自选股列表说明。")
    stock_symbols: list[StockSymbol] = Field(default_factory=list, max_length=MAX_STOCK_GROUP_SIZE)


class WatchlistUpdate(BaseModel):
    name: WatchlistName | None = None
    add_stock_symbols: list[StockSymbol] = Field(
        default_factory=list, max_length=MAX_STOCK_GROUP_SIZE
    )
    remove_item_ids: list[str] = Field(default_factory=list)
    stock_display_names: dict[StockSymbol, FavoriteName] = Field(
        default_factory=dict, max_length=MAX_STOCK_GROUP_SIZE
    )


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
    display_name: str | None = None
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
    is_default: bool
    description: str | None
    items: list[WatchlistItemRead]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
