from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

MarketBreadthStatus = Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]
BreadthBenchmarkSymbol = Literal["000985.CSI", "000300.SH"]
BreadthObservation = Literal["advance_narrowing", "decline_narrowing", "polarization"]


class BreadthShareRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    count: int
    eligible: int
    ratio: FiniteFloat


class BreadthExtremesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    high_count: int
    low_count: int
    eligible: int
    high_ratio: FiniteFloat
    low_ratio: FiniteFloat
    balance: FiniteFloat


class MarketBreadthPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    up: int
    down: int
    flat: int
    suspended: int
    advance_ratio: FiniteFloat
    advance_ratio_5: FiniteFloat | None
    breadth_change_20_5: FiniteFloat | None
    above_ma: dict[int, BreadthShareRead]
    extremes: dict[int, BreadthExtremesRead]
    median_return: FiniteFloat | None = None
    up_down_volume_ratio: FiniteFloat | None = None


class MarketBreadthRead(BaseModel):
    status: MarketBreadthStatus
    source: Literal["TuShare"] = "TuShare"
    target_date: date | None = None
    available_sessions: int = 0
    requested_sessions: int = 0
    rows: list[MarketBreadthPointRead]
    trading_days: list[date] = Field(default_factory=list)


class BreadthExtremesChangeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    high_change: int
    low_change: int
    observations: tuple[BreadthObservation, ...]


class BreadthBenchmarkPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    close: FiniteFloat | None
    return_ratio: FiniteFloat | None
    changes: dict[int, BreadthExtremesChangeRead]


class MarketBreadthHistoryRead(BaseModel):
    status: MarketBreadthStatus
    target_date: date | None
    trading_days: list[date]
    rows: list[MarketBreadthPointRead]
    benchmark_symbol: BreadthBenchmarkSymbol
    benchmark: list[BreadthBenchmarkPointRead]
