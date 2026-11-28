from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

MarketRiskDataStatus = Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]


class MarketIndexRiskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    return20: FiniteFloat | None
    volatility20: FiniteFloat | None
    volatility_baseline: FiniteFloat | None
    atr14_ratio: FiniteFloat | None
    downside_volatility20: FiniteFloat | None
    drawdowns: dict[int, FiniteFloat | None]
    regime: Literal["low_vol_up", "high_vol_up", "low_vol_down", "high_vol_down", "flat"] | None
    maximum_drawdown60: FiniteFloat | None = None
    drawdown_percentile: FiniteFloat | None = None
    volatility_percentile: FiniteFloat | None = None


class MarketStockRiskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    eligible: int
    extreme_down: int
    extreme_down_ratio: FiniteFloat | None
    limit_eligible: int
    limit_down: int
    limit_down_ratio: FiniteFloat | None
    correlation_eligible: int
    correlation20: FiniteFloat | None
    gap_eligible: int
    gap_down_ratio: FiniteFloat | None
    gap_p05: FiniteFloat | None
    gap_median: FiniteFloat | None
    gap_p95: FiniteFloat | None


class MarketRiskPointRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    index: MarketIndexRiskRead
    stocks: MarketStockRiskRead
    status: Literal["normal", "review", "veto", "insufficient"]
    triggers: tuple[
        Literal[
            "limit_down", "extreme_down", "gap_correlation", "drawdown", "high_vol_down", "missing"
        ],
        ...,
    ]


class MarketRiskRulesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    limit_down_ratio: FiniteFloat
    extreme_down_ratio: FiniteFloat
    gap_down_ratio: FiniteFloat
    correlation: FiniteFloat
    drawdown60: FiniteFloat
    limit_coverage: FiniteFloat
    correlation_coverage: FiniteFloat
    extreme_return_cutoff: FiniteFloat
    gap_down_cutoff: FiniteFloat


class MarketRiskRead(BaseModel):
    status: MarketRiskDataStatus
    target_date: date | None = None
    benchmark_symbol: Literal["000985.CSI"] = "000985.CSI"
    rules: MarketRiskRulesRead | None = None
    rows: list[MarketRiskPointRead]
