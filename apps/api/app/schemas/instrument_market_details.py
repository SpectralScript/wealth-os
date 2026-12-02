from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.market_industry_directory import StockIndustryRead
from app.schemas.market_stock_themes import StockThemeMembershipsRead
from app.schemas.market_structure import BoardIndexRead
from app.schemas.stock_listing import StockListingBoard

MarketDetailSection = Literal["profile", "metrics", "reports"]
MarketDetailStatus = Literal[
    "ok", "empty", "unavailable", "unconfigured", "permission", "unsupported"
]


class InstrumentMarketFieldRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    value: str | FiniteFloat
    unit: Literal["text", "number", "date", "ratio", "multiple", "cny", "cny_per_unit"]


class InstrumentMarketConstituentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    weight: FiniteFloat | None
    name: str | None = None
    listing_board: StockListingBoard | None = None
    industry: StockIndustryRead | None = Field(default=None, exclude_if=lambda value: value is None)


class InstrumentMarketNavRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    observation_date: date
    published_date: date
    unit_nav: FiniteFloat


class InstrumentMarketDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: Literal["TuShare", "Wind", "WealthQuant"] = "TuShare"
    listing_board: StockListingBoard | None = None
    industry: StockIndustryRead | None = Field(default=None, exclude_if=lambda value: value is None)
    stock_themes: StockThemeMembershipsRead | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    status: MarketDetailStatus
    observation_date: date | None = None
    published_date: date | None = None
    fields: list[InstrumentMarketFieldRead] = Field(default_factory=list)
    constituents: list[InstrumentMarketConstituentRead] = Field(default_factory=list)
    constituent_count: int | None = None
    constituent_basis: (
        Literal["weight_snapshot", "industry_membership", "equal_weight_sample", "stock_group"]
        | None
    ) = None
    nav_history: list[InstrumentMarketNavRead] = Field(default_factory=list)


class BoardConstituentsRead(InstrumentMarketDetailRead):
    board_index: BoardIndexRead | None = None


class MarketPriceAnalyticsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rsi_20: FiniteFloat | None
    momentum_5: FiniteFloat | None
    momentum_20: FiniteFloat | None
    momentum_60: FiniteFloat | None
    volatility_20: FiniteFloat | None
    maximum_drawdown_60: FiniteFloat | None
