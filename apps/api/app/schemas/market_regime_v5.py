from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.schemas.market_breadth import BreadthShareRead

RegimeCode = Literal["M0", "M1", "M2", "M3", "M4", "M5", "M6"]


class RotationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    industries: int
    top_k: int
    positive_ratio: FiniteFloat | None
    dispersion20: FiniteFloat | None
    top_k_retention: FiniteFloat | None
    rank_spearman: FiniteFloat | None
    quadrant: Literal["wide_persistent", "wide_fast", "narrow_persistent", "narrow_fast"] | None


class ScopedRegimeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    labels: tuple[RegimeCode, ...]
    trend_rate20: FiniteFloat | None
    absolute_return20: FiniteFloat | None
    relative_log_return20: FiniteFloat | None


class RegimeMeasurementsRead(BaseModel):
    breadth: dict[int, BreadthShareRead]
    advance_ratio: FiniteFloat | None
    median_return: FiniteFloat | None
    breadth_change5: FiniteFloat | None
    new_low_ratio20: FiniteFloat | None
    new_low_change5: FiniteFloat | None
    up_down_volume_ratio: FiniteFloat | None
    limit_down_ratio: FiniteFloat | None
    drawdown60: FiniteFloat | None
    drawdown_percentile: FiniteFloat | None
    volatility_percentile: FiniteFloat | None
    log_slope20: FiniteFloat | None
    log_slope60: FiniteFloat | None
    trend_rate20: FiniteFloat | None
    trend_rate60: FiniteFloat | None
    r2_20: FiniteFloat | None
    benchmark_overnight_return: FiniteFloat | None
    benchmark_intraday_return: FiniteFloat | None


class MarketRegimeV5Read(BaseModel):
    version: str
    market: RegimeCode
    labels: tuple[RegimeCode, ...]
    proposed: RegimeCode
    transition: Literal[
        "stable", "confirming", "confirmed", "hysteresis", "missing", "risk_override"
    ]
    confirmation_days: int
    candidate_days: int
    checks: dict[RegimeCode, dict[str, bool | None]]
    rotation: RotationRead
    sectors: tuple[ScopedRegimeRead, ...]
    themes: tuple[ScopedRegimeRead, ...] = ()
    measurements: RegimeMeasurementsRead
    thresholds: dict[str, FiniteFloat]
    broad_exit_breadth20: FiniteFloat


class LocalRegimeRead(BaseModel):
    trade_date: date | None = None
    state: ScopedRegimeRead | None = None
