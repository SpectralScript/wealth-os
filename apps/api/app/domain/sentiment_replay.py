"""冻结后导入的分钟盘口、结算原价、队列和纸面结果。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from app.domain.leading_momentum import Code, StockCode
from app.domain.leading_momentum_replay import (
    LeadingExecutionStockInput,
    LeadingReplayCostInput,
    RawPrice,
)
from app.domain.sentiment_research import (
    SentimentAssessmentRead,
    SentimentDayInput,
    ThemeEventInput,
    ThemeLinkInput,
)
from app.domain.strategy_applications import FixedFields

Shares = Annotated[int, Field(ge=0, le=10**10, strict=True)]
OrderSide = Literal["buy", "sell"]


class SentimentExecutionCostInput(LeadingReplayCostInput):
    participation: Annotated[Decimal, Field(gt=0, le=1)] = Decimal("0.25")


class SentimentMinuteInput(FixedFields):
    symbol: StockCode
    at: AwareDatetime
    known_at: AwareDatetime
    bid: RawPrice | None
    ask: RawPrice | None
    bid_shares: Shares
    ask_shares: Shares
    upper: RawPrice
    lower: RawPrice
    suspended: bool
    source_version: Code
    buy_ceiling: RawPrice | None = None
    sell_floor: RawPrice | None = None
    corporate_action: bool | None = None


class SentimentDailyMarkInput(FixedFields):
    symbol: StockCode
    day: date
    known_at: AwareDatetime
    opening: RawPrice
    close: RawPrice
    upper: RawPrice
    lower: RawPrice
    corporate_action: bool
    source_version: Code


class SentimentQueueInput(FixedFields):
    symbol: StockCode
    side: OrderSide
    order_at: AwareDatetime
    through_at: AwareDatetime
    known_at: AwareDatetime
    price: RawPrice
    ahead: Shares
    executed: Shares
    cancelled_ahead: Shares
    complete: bool
    source_version: Code


class SentimentConfirmationInput(FixedFields):
    symbol: StockCode
    theme: Code
    at: AwareDatetime
    known_at: AwareDatetime
    opening: RawPrice
    price: RawPrice
    vwap: RawPrice
    turnover: Annotated[Decimal, Field(ge=0, le=1e12)]
    median_turnover: Annotated[Decimal, Field(gt=0, le=1e12)]
    theme_excess: Annotated[Decimal, Field(ge=-1, le=10)]
    strong_feedback: Annotated[Decimal, Field(ge=-1, le=10)]
    stop: RawPrice
    target: RawPrice
    risk_veto: bool | None
    source_version: Code


class SentimentReplayInput(FixedFields):
    evidence_id: UUID
    as_of: AwareDatetime
    sessions: Annotated[tuple[date, ...], Field(min_length=1, max_length=20)]
    observations: Annotated[tuple[SentimentDayInput, ...], Field(max_length=20)] = ()
    events: Annotated[tuple[ThemeEventInput, ...], Field(max_length=250)] = ()
    themes: Annotated[tuple[ThemeLinkInput, ...], Field(max_length=3000)] = ()
    quotes: Annotated[tuple[SentimentMinuteInput, ...], Field(max_length=12000)]
    marks: Annotated[tuple[SentimentDailyMarkInput, ...], Field(max_length=12000)]
    queues: Annotated[tuple[SentimentQueueInput, ...], Field(max_length=12000)] = ()
    instruments: Annotated[tuple[LeadingExecutionStockInput, ...], Field(max_length=3500)]
    cost: SentimentExecutionCostInput = Field(default_factory=SentimentExecutionCostInput)
    confirmations: Annotated[tuple[SentimentConfirmationInput, ...], Field(max_length=12000)] = ()


class SentimentAttemptRead(FixedFields):
    at: AwareDatetime
    side: OrderSide
    requested: int
    price: Decimal | None
    visible: int | None
    possible_after_queue: int | None
    ahead: int | None
    traded: int | None
    cancellations: int | None
    filled: int
    execution_price: Decimal | None
    status: str
    reason: str | None
    quote_source: str | None = None
    queue_source: str | None = None
    queue_through: AwareDatetime | None = None


class SentimentFillRead(FixedFields):
    horizon: int
    status: str
    entry: SentimentAttemptRead | None
    exit: SentimentAttemptRead | None
    remaining: int
    fees: Decimal
    overnight: Decimal | None
    net_return: Decimal | None
    request_hash: str | None
    exit_signal_on: date | None = None
    exit_rule: str | None = None
    exit_attempts: tuple[SentimentAttemptRead, ...] = ()


class SentimentDecisionRead(FixedFields):
    at: AwareDatetime | None
    known_at: AwareDatetime | None
    source_version: str | None
    admitted: bool | None
    gates: dict[str, bool | None]
    floor: Decimal | None = None
    ceiling: Decimal | None = None


class SentimentOutcomeRead(FixedFields):
    symbol: StockCode
    variant: str
    event_id: str | None
    exit_reason: str | None
    executions: tuple[SentimentFillRead, ...]
    confirmation: SentimentDecisionRead | None = None


class SentimentComparisonRead(FixedFields):
    variant: str
    horizon: int
    population: int
    attempted: int
    entered: int
    completed: int
    cash: int
    unresolved: int
    net_mean: Decimal | None
    overnight_mean: Decimal | None
    overnight_negative: int
    overnight_count: int
    paired_count: int
    net_difference: Decimal | None
    reference_variant: str | None


class SentimentReplayRead(FixedFields):
    input_fingerprint: str
    as_of: AwareDatetime
    updated: SentimentAssessmentRead
    comparisons: tuple[SentimentComparisonRead, ...]
    outcomes: tuple[SentimentOutcomeRead, ...]
    events: tuple[ThemeEventInput, ...]
