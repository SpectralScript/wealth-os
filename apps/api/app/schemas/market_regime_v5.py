from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.market_breadth import BreadthShareRead
from app.schemas.market_risk import MarketRiskRulesRead

RegimeCode = Literal["M0", "M1", "M2", "M3", "M4", "M5", "M6"]
LocalRegimeKind = Literal["stock", "fund"]


class RegimeRuleRead(BaseModel):
    label: str
    passed: bool | None
    observed: FiniteFloat | None = None
    operator: Literal["gt", "lt", "ge", "le"] | None = None
    threshold: FiniteFloat | None = None
    unit: Literal["percent", "daily_rate", "points", "number"] = "percent"
    note: str | None = None


class RotationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    industries: int
    top_k: int
    positive_ratio: FiniteFloat | None
    dispersion20: FiniteFloat | None
    top_k_retention: FiniteFloat | None
    rank_spearman: FiniteFloat | None
    quadrant: Literal["wide_persistent", "wide_fast", "narrow_persistent", "narrow_fast"] | None
    expected_industries: int | None = None
    previous_leaders: tuple[str, ...] = ()
    current_leaders: tuple[str, ...] = ()


class ScopedRegimeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    labels: tuple[RegimeCode, ...]
    trend_rate20: FiniteFloat | None
    absolute_return20: FiniteFloat | None
    relative_log_return20: FiniteFloat | None
    rules: dict[RegimeCode, dict[str, RegimeRuleRead]] = Field(default_factory=dict)
    strength_reading: Literal[
        "up_and_leading",
        "up_but_lagging",
        "down_but_leading",
        "down_and_lagging",
        "flat",
        "unknown",
    ] = "unknown"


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
    trend_rate5: FiniteFloat | None = None
    prior_drawdown: FiniteFloat | None = None
    correlation20: FiniteFloat | None = None
    r2_60: FiniteFloat | None = None
    advance_eligible: int | None = None
    new_low_eligible20: int | None = None
    benchmark_close_return: FiniteFloat | None = None
    benchmark_overnight_return20: FiniteFloat | None = None
    benchmark_intraday_return20: FiniteFloat | None = None
    benchmark_close_return20: FiniteFloat | None = None


class RegimeIndicatorReadings(BaseModel):
    trend20: Literal["steady_up", "uneven_up", "flat", "steady_down", "uneven_down", "unknown"]
    trend60: Literal["steady_up", "uneven_up", "flat", "steady_down", "uneven_down", "unknown"]
    participation: Literal[
        "broad_up", "broad_down", "narrow_up", "resilient_down", "mixed", "unknown"
    ]
    repair: Literal["repair", "easing", "deteriorating", "mixed", "unknown"]
    stress: Literal["both", "volatility", "drawdown", "none", "unknown"]
    return_structure: Literal["offsetting", "overnight", "intraday", "balanced", "unknown"]


class RegimeDimensionsRead(BaseModel):
    direction: Literal["up", "down", "flat", "mixed", "unknown"]
    breadth: Literal["wide", "moderate", "narrow", "unknown"]
    dispersion: Literal["high", "low", "unknown"]
    persistence: Literal["persistent", "fast", "mixed", "unknown"]
    risk: Literal["low", "normal", "high", "veto", "unknown"]
    repair: Literal["repairing", "exhaustion", "drawdown", "no_deep_drawdown", "unknown"]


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
    rules: dict[RegimeCode, dict[str, RegimeRuleRead]] = Field(default_factory=dict)
    risk_rules: MarketRiskRulesRead | None = None
    rotation: RotationRead
    sectors: tuple[ScopedRegimeRead, ...]
    themes: tuple[ScopedRegimeRead, ...] = ()
    measurements: RegimeMeasurementsRead
    dimensions: RegimeDimensionsRead | None = None
    indicator_readings: RegimeIndicatorReadings | None = None
    thresholds: dict[str, FiniteFloat]
    broad_exit_breadth20: FiniteFloat


class LocalRegimeRead(BaseModel):
    trade_date: date | None = None
    state: ScopedRegimeRead | None = None
    kind: LocalRegimeKind = "stock"
    status: Literal["ok", "pending", "empty", "unavailable", "unconfigured"] = "empty"
