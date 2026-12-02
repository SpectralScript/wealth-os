from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat
from wealth_quant.features.market_anomalies import AnomalyCode, Family, Trend
from wealth_quant.features.market_anomaly_rules import Profile

AnomalyScope = Literal["stock", "market", "industry", "theme", "custom"]
AnomalyScopeFilter = Literal[AnomalyScope, "index"]


class MarketAnomalyRuleRead(BaseModel):
    code: AnomalyCode
    label: str
    description: str
    family: Family
    profiles: tuple[Profile, ...]
    index_description: str | None = None


class MarketAnomalyRead(BaseModel):
    symbol: str
    name: str
    scope: AnomalyScope
    target: Literal["stock", "index", "equal-weight", "industry", "theme", "stock-group"]
    code: AnomalyCode
    trend: Trend | None = None
    window: int
    move: FiniteFloat | None = None
    baseline_move: FiniteFloat | None = None
    volatility_multiple: FiniteFloat | None = None
    fit: FiniteFloat | None = None
    distance: FiniteFloat | None = None
    absolute_threshold: FiniteFloat | None = None
    historical_cutoff: FiniteFloat | None = None
    relative_return: FiniteFloat | None = None
    market_return: FiniteFloat | None = None
    market_breadth: FiniteFloat | None = None
    opening_gap: FiniteFloat | None = None
    intraday_excursion: FiniteFloat | None = None
    recovered_fraction: FiniteFloat | None = None
    amount_ratio: FiniteFloat | None = None
    volatility_now: FiniteFloat | None = None
    volatility_reference: FiniteFloat | None = None
    market_beta: FiniteFloat | None = None
    expected_return: FiniteFloat | None = None
    market_residual: FiniteFloat | None = None
    daily_volatility: FiniteFloat | None = None
    constituent_up: FiniteFloat | None = None
    constituent_down: FiniteFloat | None = None
    constituent_sample: int | None = None
    constituent_total: int | None = None


class MarketAnomalyCoverage(BaseModel):
    eligible: int = 0
    analyzed: int = 0
    pending: int = 0


class MarketAnomaliesRead(BaseModel):
    status: Literal["waiting", "running", "partial", "ready", "unconfigured", "unavailable"]
    trade_date: date | None = None
    updated_at: datetime | None = None
    trading_days: list[date] = Field(default_factory=list)
    coverage: dict[AnomalyScope, MarketAnomalyCoverage] = Field(default_factory=dict)
    limit_days: int = 0
    limit_eligible: int = 0
    limit_analyzed: int = 0
    stock_session_analyzed: int = 0
    stock_amount_analyzed: int = 0
    stock_volatility_analyzed: int = 0
    stock_rounding_analyzed: int = 0
    board_benchmark_days: int = 0
    catalog_complete: bool = True
    total: int = 0
    items: list[MarketAnomalyRead] = Field(default_factory=list)
    rules: list[MarketAnomalyRuleRead]
    baseline_rule: str
