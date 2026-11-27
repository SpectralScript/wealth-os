from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

from app.schemas.market_environment import MarketCode
from app.schemas.market_opportunity import MarketOpportunitiesRead, StrategyCode


class MarketExampleMetricRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    value: FiniteFloat | None
    previous: FiniteFloat | None = None


class MarketExampleIndustryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    relative20: FiniteFloat | None
    checks: dict[str, bool | None]


class MarketEnvironmentExampleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Literal["defensive_divergence", "technology_rebound", "communication_leadership"]
    hypothesis: Literal["M2", "M4"] | None
    market: MarketCode
    reason: Literal["confirmed", "missing", "conflict", "undecided"]
    risk: Literal["low", "normal", "high", "veto", "unknown"]
    metrics: tuple[MarketExampleMetricRead, ...]
    rule_market: MarketCode
    checks: dict[str, bool | None]
    industries: tuple[MarketExampleIndustryRead, ...]
    focus: tuple[StrategyCode, ...]
    opportunities: MarketOpportunitiesRead
