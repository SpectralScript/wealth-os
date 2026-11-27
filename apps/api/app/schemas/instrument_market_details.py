from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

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
    weight: FiniteFloat


class InstrumentMarketNavRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    observation_date: date
    published_date: date
    unit_nav: FiniteFloat


class InstrumentMarketDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: Literal["TuShare", "Wind"] = "TuShare"
    status: MarketDetailStatus
    observation_date: date | None = None
    published_date: date | None = None
    fields: list[InstrumentMarketFieldRead] = Field(default_factory=list)
    constituents: list[InstrumentMarketConstituentRead] = Field(default_factory=list)
    constituent_count: int | None = None
    nav_history: list[InstrumentMarketNavRead] = Field(default_factory=list)


class MarketPriceAnalyticsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rsi_20: FiniteFloat | None
    momentum_5: FiniteFloat | None
    momentum_20: FiniteFloat | None
    momentum_60: FiniteFloat | None
    volatility_20: FiniteFloat | None
    maximum_drawdown_60: FiniteFloat | None
