from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

MarketActivityStatus = Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]


class MarketActivityPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    amount_cny: FiniteFloat
    mean_amount_20_cny: FiniteFloat | None
    vr20: FiniteFloat | None
    vr20_percentile_60: FiniteFloat | None
    volume_band: Literal["very_low", "low", "normal", "high", "very_high"] | None
    benchmark_return: FiniteFloat | None
    advance_ratio: FiniteFloat
    price_volume: (
        Literal["expanded_up", "expanded_down", "contracted_up", "contracted_down", "neutral"]
        | None
    )


class IndustryActivityRowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    industry_code: str
    name: str
    amount_cny: FiniteFloat
    share: FiniteFloat
    share_change_5: FiniteFloat | None
    relative_strength_5: FiniteFloat | None
    relative_strength_change_5: FiniteFloat | None
    up: int
    eligible: int
    up_change_5: int | None
    jointly_improving: bool


class IndustryActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    previous_date: date | None
    classified_share: FiniteFloat
    unclassified_amount_cny: FiniteFloat
    rows: list[IndustryActivityRowRead]


class MarketActivityRead(BaseModel):
    status: MarketActivityStatus
    industry_status: MarketActivityStatus
    target_date: date | None = None
    trading_days: list[date]
    rows: list[MarketActivityPointRead]
    industry: IndustryActivityRead | None = None
