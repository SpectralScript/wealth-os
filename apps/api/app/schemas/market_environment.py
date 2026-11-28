from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from app.schemas.market_core_factors import MarketCoreFactorsRead
from app.schemas.market_opportunity import MarketOpportunitiesRead, StrategyCode
from app.schemas.market_regime_v5 import MarketRegimeV5Read

MarketEnvironmentStatus = Literal["loading", "ok", "incomplete", "unconfigured", "unavailable"]
MarketCode = Literal["M0", "M1", "M2", "M3", "M4", "M5"]


class MarketEnvironmentIndustryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    return20: FiniteFloat | None
    relative20: FiniteFloat | None
    top5_persistence: FiniteFloat | None
    above_ma20: FiniteFloat | None
    slope20: FiniteFloat | None = None
    amount_share_change5: FiniteFloat | None = None


class MarketEnvironmentEvidenceRead(BaseModel):
    return60: FiniteFloat | None
    return120: FiniteFloat | None
    return250: FiniteFloat | None
    slope5: FiniteFloat | None
    slope20: FiniteFloat | None
    slope60: FiniteFloat | None
    r2_20: FiniteFloat | None
    er20: FiniteFloat | None
    breadth20: FiniteFloat | None
    breadth60: FiniteFloat | None
    advance_ratio5: FiniteFloat | None
    breadth_change5: FiniteFloat | None
    high_low_balance20: FiniteFloat | None
    vr20: FiniteFloat | None
    rising_industry_ratio: FiniteFloat | None
    covered_industries: int
    leaders: tuple[MarketEnvironmentIndustryRead, ...]

    return20: FiniteFloat | None = None
    ma20: FiniteFloat | None = None
    ma60: FiniteFloat | None = None
    acc: FiniteFloat | None = None
    ma_crosses20: int | None = None
    previous_drawdown: FiniteFloat | None = None
    weighted_slope20: FiniteFloat | None = None
    weighted_slope60: FiniteFloat | None = None
    low_change5: FiniteFloat | None = None
    sector_turnover: FiniteFloat | None = None
    premium: FiniteFloat | None = None
    premium_positive: FiniteFloat | None = None
    repair_sectors: tuple[str, ...] = ()


class MarketResearchRouteRead(BaseModel):
    mode: Literal["research", "review", "observe", "blocked", "pending"]
    candidates: tuple[StrategyCode, ...]
    allowed: tuple[StrategyCode, ...]
    directives: tuple[StrategyCode | Literal["OBSERVE_ONLY"], ...] = ("OBSERVE_ONLY",)


class MarketTransitionRead(BaseModel):
    version: str
    daily: MarketCode
    previous: MarketCode
    candidate: MarketCode | None
    candidate_days: int
    confirmation_days: int
    broad_exit_breadth20: FiniteFloat
    broad_entry_breadth20: FiniteFloat
    reason: Literal["stable", "confirming", "confirmed", "hysteresis", "missing"]
    risk_override: bool


class MarketEnvironmentStateRead(BaseModel):
    market: MarketCode
    long_term: Literal["up", "range", "down", "unknown"]
    swing: Literal["broad_up", "structural_up", "range", "rebound", "down", "unknown"]
    sentiment: (
        Literal["ice", "repair", "ferment", "climax", "divergence", "retreat", "mixed"] | None
    )
    risk: Literal["low", "normal", "high", "veto", "unknown"]
    reason: Literal["confirmed", "missing", "conflict", "undecided"]
    missing: tuple[
        Literal["trend", "quality", "breadth", "activity", "structure", "sentiment", "risk"], ...
    ]
    matches: tuple[MarketCode, ...]
    route: MarketResearchRouteRead
    evidence: MarketEnvironmentEvidenceRead
    risk_triggers: tuple[str, ...]
    transition: MarketTransitionRead | None = None
    opportunities: MarketOpportunitiesRead | None = None
    core_factors: MarketCoreFactorsRead | None = None
    range_state: Literal["M3a", "M3b", "M3c"] | None = None
    rebound_stage: Literal["decline", "exhaustion", "repair", "expansion", "fade"] | None = None
    cross_check: Literal["aligned", "divergent", "mixed", "unknown"] | None = None
    checks: dict[str, dict[str, bool | None]] = Field(default_factory=dict)


class MarketEnvironmentRead(BaseModel):
    status: MarketEnvironmentStatus
    trade_date: date | None = None
    model_version: str | None = None
    engine_version: str | None = None
    state: MarketEnvironmentStateRead | None = None
    regime_v5: MarketRegimeV5Read | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
