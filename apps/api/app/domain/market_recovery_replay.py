"""超跌修复成本后对照的实际 ETF 原价与结果。"""

from datetime import date
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat

from app.domain.market_recovery import (
    RecoveryAssessmentRead,
    RecoveryBarInput,
    RecoveryConstituentsInput,
    RecoveryScope,
    RecoverySignalRead,
)
from app.domain.sector_rotation_replay import (
    EtfReplayTape,
    RotationQuoteInput,
    RotationTradingRuleInput,
)
from app.domain.strategy_applications import FixedFields


class RecoveryReplayInput(EtfReplayTape):
    evidence_id: UUID
    as_of: AwareDatetime
    followup_sessions: Annotated[tuple[date, ...], Field(max_length=75)] = ()
    bars: Annotated[tuple[RecoveryBarInput, ...], Field(max_length=75)] = ()
    constituents: Annotated[tuple[RecoveryConstituentsInput, ...], Field(max_length=75)] = ()
    quotes: Annotated[tuple[RotationQuoteInput, ...], Field(max_length=12_000)]
    rules: Annotated[tuple[RotationTradingRuleInput, ...], Field(max_length=600)]


class RecoveryFillRead(FixedFields):
    horizon: int
    status: str
    buy_on: date | None
    planned_exit_on: date | None
    sold_on: date | None
    bought: int
    sold: int
    remaining: int
    fees: FiniteFloat
    net_return: FiniteFloat | None
    issue_counts: dict[str, int]


class RecoveryOutcomeRead(FixedFields):
    origin: date
    variant: str
    signal: RecoverySignalRead | None
    outcomes: tuple[RecoveryFillRead, ...]


class RecoveryComparisonRead(FixedFields):
    variant: str
    horizon: int
    episodes: int
    exited: int
    cash: int
    unresolved: int
    positive: int
    average_net_return: FiniteFloat | None
    fees: FiniteFloat
    reference_variant: str | None
    paired_episodes: int
    average_net_difference: FiniteFloat | None


class RecoveryReplayRead(FixedFields):
    scope: RecoveryScope
    index: str
    as_of: AwareDatetime
    initial_cash: FiniteFloat
    input_fingerprint: str
    comparisons: tuple[RecoveryComparisonRead, ...]
    outcomes: tuple[RecoveryOutcomeRead, ...]
    updated: RecoveryAssessmentRead
