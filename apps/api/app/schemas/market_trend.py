from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.market_moving_averages import MovingAveragePatternRead


@dataclass(frozen=True, slots=True)
class MarketTrendParameters:
    ma_windows: tuple[int, ...]
    slope_windows: tuple[int, int, int]
    acc_windows: tuple[int, int]
    ma_tolerance: float
    zero_tolerance: float

class MarketTrendPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    moving_averages: dict[int, FiniteFloat | None]
    slopes: dict[int, FiniteFloat | None]
    acceleration: FiniteFloat | None
    ma_alignment: str | None
    ma_repair: bool | None
    slope_regime: str | None
    acceleration_regime: str | None
    regression_r2: dict[int, FiniteFloat | None]
    efficiency_ratio: dict[int, FiniteFloat | None]
    ma_patterns: tuple[MovingAveragePatternRead, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
