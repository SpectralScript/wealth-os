"""个股反转回放的原价资料、不同形成窗和多头组合结果。"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import AwareDatetime, Field, model_validator

from app.domain.leading_momentum import Code, StockCode
from app.domain.leading_momentum_replay import (
    LeadingEventReturnRead,
    LeadingExecutionBarInput,
    LeadingReplayInput,
)
from app.domain.residual_reversal import (
    ReversalAssessmentRead,
    ReversalEventInput,
    ReversalScope,
    ReversalSignalRead,
    ReversalStockDayInput,
)
from app.domain.strategy_applications import FixedFields


class ReversalExecutionBarInput(LeadingExecutionBarInput):
    volume_known_at: AwareDatetime
    source_version: Code

    @model_validator(mode="after")
    def _prior_volume(self) -> "ReversalExecutionBarInput":
        if self.volume_known_at > self.open_known_at:
            raise ValueError("容量资料须在原价开盘报价可知前已经获得。")
        return self


class ReversalReplayInput(LeadingReplayInput):
    stocks: Annotated[
        dict[StockCode, Annotated[tuple[ReversalStockDayInput, ...], Field(max_length=55)]],
        Field(max_length=120),
    ]  # type: ignore[assignment]
    events: Annotated[tuple[ReversalEventInput, ...], Field(max_length=240)] = ()
    execution: Annotated[tuple[ReversalExecutionBarInput, ...], Field(max_length=6_600)]


class ReversalOutcomeRead(FixedFields):
    symbol: StockCode
    variant: str
    signal: ReversalSignalRead | None
    exit_reason: str | None
    exit_observed_on: date | None
    executions: tuple[LeadingEventReturnRead, ...]
    matched_symbol: StockCode | None = None


class ReversalComparisonRead(FixedFields):
    variant: str
    horizon: int
    observations: int
    closed: int
    cash: int
    unresolved: int
    net_mean: Decimal | None
    reference_variant: str | None
    paired: int
    paired_net_difference: Decimal | None
    median_net_return: Decimal | None = None
    positive_closed: int | None = None


class ReversalPortfolioRead(FixedFields):
    horizon: int
    state: str
    attempted: int
    filled_entries: int
    exited: int
    fees: Decimal
    net_return: Decimal | None
    remaining: dict[StockCode, int]
    request_hash: str | None


class ReversalReplayRead(FixedFields):
    input_fingerprint: str
    as_of: AwareDatetime
    scope: ReversalScope
    confirmation_complete: bool
    updated: ReversalAssessmentRead
    events: tuple[ReversalEventInput, ...]
    comparison: tuple[ReversalComparisonRead, ...]
    outcomes: tuple[ReversalOutcomeRead, ...]
    portfolio: tuple[ReversalPortfolioRead, ...]
