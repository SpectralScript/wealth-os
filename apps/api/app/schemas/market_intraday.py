from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat


class MarketIntradayIndustryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    return_ratio: FiniteFloat
    constituents: int


class MarketIntradayPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    observed_at: datetime
    stocks: int
    advance_ratio: FiniteFloat
    breadth20: FiniteFloat | None
    breadth20_sample: int
    extreme_down_ratio: FiniteFloat
    amount_cny: FiniteFloat | None
    comparable_sessions: int
    vr20_same_time: FiniteFloat | None
    leaders: tuple[MarketIntradayIndustryRead, ...]


IntradayCheckpointStatus = Literal["awaiting", "observed", "missing", "unverified", "closed"]


class MarketIntradayCheckpointRead(BaseModel):
    slot: str
    status: IntradayCheckpointStatus
    point: MarketIntradayPointRead | None = None


class MarketIntradayRead(BaseModel):
    status: Literal["ready", "closed", "unconfigured", "unavailable"]
    trade_date: date
    checkpoints: tuple[MarketIntradayCheckpointRead, ...]
