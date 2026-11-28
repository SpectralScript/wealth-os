"""行业 ETF 研究回放的原价、制度和费用输入。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat

from app.domain.sector_rotation import Code, ETFCode, RotationSnapshotInput, RotationVersion
from app.domain.strategy_applications import FixedFields


class RotationQuoteInput(FixedFields):
    symbol: ETFCode
    at: AwareDatetime
    available_at: AwareDatetime
    price: Annotated[FiniteFloat, Field(ge=0.001, le=1_000_000)]
    upper: Annotated[FiniteFloat, Field(ge=0.001, le=1_000_000)] | None
    lower: Annotated[FiniteFloat, Field(ge=0.001, le=1_000_000)] | None
    adv_yuan: Annotated[FiniteFloat, Field(ge=0, le=1e12)]
    adv_as_of: date
    source_version: Code
    paused: bool | None = None


class RotationTradingRuleInput(FixedFields):
    symbol: ETFCode
    subtype: Code
    effective_from: date
    effective_to: date
    available_on: date
    sell_sessions: Annotated[int, Field(ge=0, le=20)]
    cash_sessions: Annotated[int, Field(ge=0, le=20)]
    source_version: Code


class RotationCashEventInput(FixedFields):
    event_id: Code
    asset_id: ETFCode
    record_date: date
    ex_date: date
    cash_per_share: Annotated[Decimal, Field(gt=0, max_digits=16, decimal_places=8)]
    payment_date: date
    source_version: Code


class RotationConversionInput(FixedFields):
    symbol: ETFCode
    effective_on: date
    numerator: Annotated[int, Field(gt=0, le=10**9)]
    denominator: Annotated[int, Field(gt=0, le=10**9)]
    source_version: Code
    rounding: Literal["exact", "ceil_per_registered_holding", "floor_per_registered_holding"] = (
        "exact"
    )


class RotationReplayCostInput(FixedFields):
    capital: Annotated[FiniteFloat, Field(gt=0, le=1e9)] = 500_000
    commission: Annotated[FiniteFloat, Field(ge=0, le=0.02)] = 0.0002
    minimum_commission: Annotated[FiniteFloat, Field(ge=0, le=1000)] = 5
    slippage_bps: Annotated[FiniteFloat, Field(ge=0, le=100)] = 5
    participation: Annotated[FiniteFloat, Field(gt=0, le=1)] = 0.01


class EtfReplayTape(FixedFields):
    quotes: Annotated[tuple[RotationQuoteInput, ...], Field(min_length=1, max_length=12_000)]
    rules: Annotated[tuple[RotationTradingRuleInput, ...], Field(min_length=1, max_length=600)]
    dividends: Annotated[tuple[RotationCashEventInput, ...], Field(max_length=150)]
    conversions: Annotated[tuple[RotationConversionInput, ...], Field(max_length=150)]
    cost: RotationReplayCostInput = Field(default_factory=RotationReplayCostInput)


class RotationReplayInput(EtfReplayTape):
    evidence_id: UUID
    sessions: Annotated[tuple[date, ...], Field(min_length=2, max_length=150)]
    snapshots: Annotated[tuple[RotationSnapshotInput, ...], Field(min_length=2, max_length=150)]


class RotationDailyRead(FixedFields):
    day: date
    equity: FiniteFloat | None
    cash: FiniteFloat


class RotationReplayVersionRead(FixedFields):
    version: RotationVersion
    equity: tuple[RotationDailyRead, ...]
    net_return: FiniteFloat | None
    excess_vs_equal_weight: FiniteFloat | None
    fees: FiniteFloat
    turnover: FiniteFloat
    fills: int
    execution_issues: dict[str, int]
    final_positions: dict[str, int]


class RotationReplayRead(FixedFields):
    input_fingerprint: str
    start: date
    end: date
    sessions: int
    initial_cash: FiniteFloat
    versions: tuple[RotationReplayVersionRead, ...]
