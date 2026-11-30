from datetime import date
from typing import Literal

from pydantic import BaseModel, FiniteFloat

from app.schemas.market_environment import MarketEnvironmentStatus
from app.schemas.market_regime_v5 import RegimeCode, ScopedRegimeRead

RecoveryScenario = Literal[
    "bull_trend",
    "bull_pullback",
    "range_panic",
    "bear_acceleration",
    "bear_rebound",
    "isolated_selloff",
    "permanent_impairment",
    "liquidity_crisis",
    "unclassified",
]
RecoveryFit = Literal[
    "priority", "selective", "observe", "inactive", "rotation", "blocked", "inapplicable"
]


class RecoveryScenarioRead(BaseModel):
    scenario: RecoveryScenario
    d1: RecoveryFit
    d2: RecoveryFit
    reason: str


class RecoveryEnvironmentRuleRead(BaseModel):
    code: RecoveryScenario
    label: str
    d1: RecoveryFit
    d2: RecoveryFit
    evidence: str


class IndustryRecoveryContextRead(BaseModel):
    state: ScopedRegimeRead
    decision: RecoveryScenarioRead
    residual10: FiniteFloat | None = None


class RecoveryMarketContextRead(BaseModel):
    market_date: date | None
    market_status: MarketEnvironmentStatus
    market_regime: RegimeCode | None
    market: RecoveryScenarioRead
    industries: tuple[IndustryRecoveryContextRead, ...]
    matrix: tuple[RecoveryEnvironmentRuleRead, ...]
