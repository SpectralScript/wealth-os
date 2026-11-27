from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.schemas.market_monitor import MarketSeriesStatus
from app.schemas.market_trend import MarketTrendPointRead


class MarketDirectionRowRead(BaseModel):
    symbol: str
    name: str
    kind: Literal["index", "equal-weight"]
    segment: Literal["benchmark", "sector"] = "benchmark"
    source: Literal["TuShare", "Wind", "WealthQuant"]
    status: MarketSeriesStatus
    trade_date: date | None
    trend: MarketTrendPointRead | None


class MarketReturnSpreadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    start_date: date
    benchmark_return: FiniteFloat
    equal_weight_return: FiniteFloat
    spread: FiniteFloat
    opposite_directions: bool


class MarketDirectionComparisonRead(BaseModel):
    symbol: str
    name: str
    trade_date: date | None
    windows: dict[int, MarketReturnSpreadRead]


class MarketDirectionRead(BaseModel):
    status: Literal["loading", "ok", "unavailable"]
    trade_date: date | None = None
    rows: list[MarketDirectionRowRead]
    comparisons: list[MarketDirectionComparisonRead]
