"""组合风险模拟及可复算的输入和结果。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints, model_validator

from app.domain.portfolio_opening import OpeningFields
from app.domain.portfolio_risk import Id

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Ratio = Annotated[Decimal, Field(ge=0, le=1, decimal_places=8)]
Amount = Annotated[Decimal, Field(ge=0, le=10**22, decimal_places=24)]
DailyReturn = Annotated[Decimal, Field(gt=-1, le=1, decimal_places=10)]
Axis = Literal["security", "issuer", "sector", "theme", "style", "event", "strategy"]
LabelAxis = Literal["issuer", "sector", "theme", "style", "event"]
Sleeve = Literal["A", "B", "C", "D", "E", "F", "ALLOC", "UNCLASSIFIED"]
GateState = Literal["pass", "veto", "unknown"]


class AdmissionBase(OpeningFields):
    portfolio_id: Id
    account_id: Id
    valuation_id: Id


class AdmissionSlice(OpeningFields):
    security: Label
    weight: Ratio
    labels: dict[LabelAxis, Annotated[tuple[Label, ...], Field(max_length=12)]]
    available_at: AwareDatetime
    version: Label
    effective_on: date
    expires_on: date | None = None


class AdmissionPosition(OpeningFields):
    instrument: Label
    value: Amount
    sleeve: Sleeve
    slices: Annotated[tuple[AdmissionSlice, ...], Field(max_length=3000)] = ()


class AdmissionSession(OpeningFields):
    day: date
    available_at: AwareDatetime
    nav_return: DailyReturn
    benchmark_return: DailyReturn | None = None
    turnover: Annotated[Decimal, Field(ge=0, le=100, decimal_places=8)] | None = None
    cash_weight: Ratio | None = None
    cash_return: DailyReturn | None = None


class AdmissionScenario(OpeningFields):
    code: Label
    loss: Ratio
    selectors: dict[Axis, Annotated[tuple[Label, ...], Field(min_length=1, max_length=30)]]
    liquidity_multiplier: Ratio = Decimal(1)
    locked_sessions: Annotated[int, Field(ge=0, le=60)] = 0


class AdmissionPolicy(OpeningFields):
    trade_risk: Ratio
    sector_limit: Ratio
    theme_limit: Ratio
    strategy_limit: Ratio
    drawdown_limit: Ratio
    daily_loss_limit: Ratio
    minimum_turnover_value: Amount
    stress_limit: Ratio


class AdmissionCandidate(OpeningFields):
    instrument: Label
    sleeve: Sleeve
    slices: Annotated[tuple[AdmissionSlice, ...], Field(max_length=3000)] = ()
    entry: Amount
    invalidation: Amount
    lot: Annotated[int, Field(strict=True, ge=1, le=100000)]
    available_turnover_value: Amount | None = None
    max_executable_quantity: Annotated[int, Field(strict=True, ge=0, le=10**12)] | None = None
    cash_reserved: Amount = Decimal(0)
    cost_rate: Ratio
    minimum_cost: Amount
    market_state: GateState = "unknown"
    strategy_state: GateState = "unknown"
    execution_state: GateState = "unknown"
    gap_loss_per_unit: Amount
    earliest_sell_sessions: Annotated[int, Field(strict=True, ge=0, le=60)]
    observed_at: AwareDatetime
    source_version: Label


class AdmissionInput(OpeningFields):
    mode: Literal["active", "allocation"]
    cutoff: AwareDatetime
    opening_cash: Amount
    available_cash: Amount | None = None
    positions: Annotated[tuple[AdmissionPosition, ...], Field(max_length=80)]
    sessions: Annotated[tuple[AdmissionSession, ...], Field(max_length=750)] = ()
    expected_sessions: Annotated[tuple[date, ...], Field(max_length=750)] = ()
    scenarios: Annotated[tuple[AdmissionScenario, ...], Field(max_length=24)]
    candidate: AdmissionCandidate | None = None
    market_state: GateState = "unknown"

    @model_validator(mode="after")
    def bound_constituents(self) -> Self:
        count = sum(len(position.slices) for position in self.positions)
        if self.candidate:
            count += len(self.candidate.slices)
        if count > 30000:
            raise ValueError("单次模拟的穿透成分总数不能超过 30000，请缩小研究范围。")
        return self


class AdmissionStudyRequest(OpeningFields):
    origin: Literal["synthetic", "user_research", "frozen_valuation"]
    valuation: AdmissionBase | None = None
    evidence: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2400)
    ]
    inputs: AdmissionInput
    policy: AdmissionPolicy


class AdmissionValuationSeed(OpeningFields):
    reference: AdmissionBase
    valuation_hash: str
    cutoff: AwareDatetime
    opening_cash: Amount
    available_cash: Amount
    positions: tuple[AdmissionPosition, ...]
    symbols: dict[str, str]


class AdmissionGate(OpeningFields):
    layer: Literal["systemic", "portfolio", "common_driver", "strategy", "execution"]
    status: GateState
    reasons: tuple[str, ...]


class AdmissionStress(OpeningFields):
    code: str
    loss_ratio: Decimal
    monetary_loss: Decimal
    contributions: dict[str, Decimal]
    coverage: Decimal
    candidate_loss: Decimal | None
    affects_candidate: bool
    locked_sessions: int
    liquidity_multiplier: Decimal


class AdmissionStatistics(OpeningFields):
    observations: int
    max_drawdown: FiniteFloat | None
    annualized_volatility: FiniteFloat | None
    downside_deviation: FiniteFloat | None
    expected_shortfall_95: FiniteFloat | None
    market_beta: FiniteFloat | None
    mean_turnover: FiniteFloat | None
    cash_ratio: Decimal
    cash_opportunity_cost: FiniteFloat | None


class AdmissionResult(OpeningFields):
    model_version: str
    mode: Literal["cash", "eligible_for_review", "allocation_review"]
    exposure: dict[str, dict[str, Decimal]]
    unknown: dict[str, Decimal]
    position_overlap: dict[str, dict[str, Decimal]]
    statistics: AdmissionStatistics
    scenarios: tuple[AdmissionStress, ...]
    gates: tuple[AdmissionGate, ...]
    quantity_limits: dict[str, int]
    maximum_quantity: int
    assumed_sell_delay_sessions: int | None


class AdmissionSource(OpeningFields):
    git_commit: str
    source_tree_sha256: str
    execution_environment_id: str


class AdmissionStudyRead(OpeningFields):
    request: AdmissionStudyRequest
    valuation_hash: str | None = None
    input_hash: str
    result: AdmissionResult
    source: AdmissionSource
