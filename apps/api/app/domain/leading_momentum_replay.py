"""主线龙头回放的后续观察、原价与事件结果。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat

from app.domain.leading_momentum import (
    Code,
    LeadingMarketInput,
    LeadingSectorDayInput,
    LeadingStockDayInput,
    StockCode,
)
from app.domain.strategy_applications import FixedFields

Money = Annotated[Decimal, Field(ge=0, le=1_000_000_000, max_digits=18, decimal_places=6)]
RawPrice = Annotated[Decimal, Field(gt=0, le=1_000_000, max_digits=12, decimal_places=4)]


class LeadingExecutionStockInput(FixedFields):
    symbol: StockCode
    exchange: Literal["SSE", "SZSE", "BSE"]
    board: Literal["main", "star", "chinext", "beijing"]
    risk_warning: bool
    known_at: AwareDatetime


class LeadingExecutionBarInput(FixedFields):
    symbol: StockCode
    day: date
    open_known_at: AwareDatetime
    close_known_at: AwareDatetime
    opening: RawPrice
    close: RawPrice
    upper: RawPrice
    lower: RawPrice
    volume_basis: Annotated[int, Field(ge=0, le=10**10)]
    suspended: bool
    corporate_action: bool
    volume_known_at: AwareDatetime | None = None
    source_version: Code | None = None


class LeadingReplayCostInput(FixedFields):
    initial_cash: Annotated[Money, Field(gt=0)] = Decimal("100000")
    quantity: Annotated[int, Field(ge=1, le=1_000_000)] = 1000
    broker_bps: Annotated[Money, Field(le=100)] = Decimal("3")
    min_commission: Annotated[Money, Field(le=1000)] = Decimal("5")
    slippage_bps: Annotated[Money, Field(le=100)] = Decimal("5")
    participation: Annotated[Money, Field(gt=0, le=1)] = Decimal("0.10")


MarketFollowup = Annotated[tuple[LeadingMarketInput, ...], Field(max_length=55)]
SectorFollowup = Annotated[tuple[LeadingSectorDayInput, ...], Field(max_length=55)]
StockFollowup = Annotated[tuple[LeadingStockDayInput, ...], Field(max_length=55)]


class LeadingReplayInput(FixedFields):
    evidence_id: UUID
    as_of: AwareDatetime
    sessions: Annotated[tuple[date, ...], Field(min_length=1, max_length=55)]
    market: MarketFollowup
    sectors: Annotated[dict[Code, SectorFollowup], Field(max_length=50)]
    stocks: Annotated[dict[StockCode, StockFollowup], Field(max_length=120)]
    instruments: Annotated[tuple[LeadingExecutionStockInput, ...], Field(max_length=120)]
    execution: Annotated[tuple[LeadingExecutionBarInput, ...], Field(max_length=6_600)]
    cost: LeadingReplayCostInput = Field(default_factory=LeadingReplayCostInput)


class LeadingFeedbackRead(FixedFields):
    symbol: str
    extension_band: str | None
    abnormal: dict[int, FiniteFloat | None]
    pullback_state: str | None
    review_reasons: tuple[str, ...]


class LeadingComparisonRead(FixedFields):
    variant: str
    horizon: int
    observations: int
    closed: int
    cash: int
    unresolved: int
    net_mean: Decimal | None
    fees: Decimal


class LeadingEventReturnRead(FixedFields):
    horizon: int
    buy_on: date | None
    sell_on: date | None
    status: str
    bought: int
    sold: int
    fees: Decimal
    net_return: Decimal | None
    execution_reason: str | None
    entry_price: Decimal | None = None
    remaining: int | None = None
    exit_trigger_on: date | None = None
    exit_rule: str | None = None
    protection_line: FiniteFloat | None = None
    peak_r: FiniteFloat | None = None


class LeadingOutcomeRead(FixedFields):
    symbol: str
    variant: str
    signal_at: AwareDatetime | None
    executions: tuple[LeadingEventReturnRead, ...]


class LeadingCohortDayRead(FixedFields):
    day: date
    equity: Decimal
    cash: Decimal


class LeadingPortfolioRead(FixedFields):
    horizon: int
    state: Literal["coverage_gap", "pending", "closed", "cash"]
    candidates: int
    opened: int
    fees: Decimal
    net_return: Decimal | None
    positions: dict[str, int] | None = None
    equity: tuple[LeadingCohortDayRead, ...]


class LeadingReplayRead(FixedFields):
    input_fingerprint: str
    as_of: AwareDatetime
    comparison: tuple[LeadingComparisonRead, ...]
    extension_comparison: tuple[LeadingComparisonRead, ...]
    feedback: tuple[LeadingFeedbackRead, ...]
    outcomes: tuple[LeadingOutcomeRead, ...]
    engine_version: str | None = None
    effective_participation: Decimal | None = None
    portfolio: tuple[LeadingPortfolioRead, ...] = ()
