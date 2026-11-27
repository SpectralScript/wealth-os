from typing import Literal

from pydantic import BaseModel, ConfigDict, FiniteFloat

MarketOpportunityFactor = Literal[
    "medium_trend",
    "momentum",
    "quality",
    "breadth",
    "breadth_repair",
    "sector_persistence",
    "acceleration",
    "short_profit",
    "event_surprise",
]
StrategyCode = Literal["A", "B", "C", "D", "E"]


class OpportunityFactorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    factor: MarketOpportunityFactor
    value: FiniteFloat | None
    weight: int


class StrategyOpportunityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    strategy: StrategyCode
    score: FiniteFloat | None
    coverage: FiniteFloat
    threshold: int
    factors: tuple[OpportunityFactorRead, ...]
    missing_core: tuple[MarketOpportunityFactor, ...]
    weak_core: tuple[MarketOpportunityFactor, ...]
    status: Literal["priority", "watch", "inactive", "pending", "veto"]
    reason: Literal[
        "qualified",
        "score",
        "weak_core",
        "missing_evidence",
        "market",
        "risk",
        "risk_review",
        "risk_unknown",
        "confirmation",
    ]


class MarketOpportunitiesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: str
    source: Literal["close", "simulation"]
    metrics: dict[MarketOpportunityFactor, FiniteFloat | None]
    rows: tuple[StrategyOpportunityRead, ...]
    priorities: tuple[StrategyCode, ...]
    summary: Literal["priorities", "observe", "inactive", "pending", "veto"]
