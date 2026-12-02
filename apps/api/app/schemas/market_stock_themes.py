from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

StockThemeStatus = Literal["loading", "partial", "ok", "unconfigured"]


class StockThemeRead(BaseModel):
    symbol: str
    name: str
    membership_date: date
    member_count: int


class StockThemeMembershipsRead(BaseModel):
    source: Literal["TuShare"] = "TuShare"
    status: StockThemeStatus
    as_of: date | None = None
    checked_themes: int = 0
    configured_themes: int = 0
    items: list[StockThemeRead] = Field(default_factory=list)


class MarketStockThemeDirectoryRead(BaseModel):
    source: Literal["TuShare"] = "TuShare"
    status: StockThemeStatus
    as_of: date | None = None
    directory_date: date | None = None
    checked_themes: int = 0
    configured_themes: int = 0
    themes: dict[str, StockThemeRead] = Field(default_factory=dict)
    by_stock: dict[str, list[str]] = Field(default_factory=dict)
