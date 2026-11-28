"""行业轮动研究方案、冻结截面和结果契约。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.strategy_applications import FixedFields

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
ETFCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ)$")]
RotationVersion = Literal["B-V0", "B-V1", "B-V2", "B-V3", "B-V4", "B-V5", "B-V6"]
RotationState = Literal["cash", "observe", "research"]
RotationScope = Literal["industry", "theme"]


class RotationPolicyInput(FixedFields):
    entry_count: Literal[3, 5] | None = None
    exit_rank: Annotated[int, Field(ge=3, le=20)] | None = None
    rebalance_sessions: Literal[5, 10] | None = None
    anchor_session: Annotated[int, Field(ge=0)] | None = None
    min_amount20: Annotated[FiniteFloat, Field(gt=0)] | None = None
    max_tracking_error: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    max_abs_premium: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None
    exit_breadth: Annotated[FiniteFloat, Field(gt=0, le=1)] | None = None


class RotationBenchmarkInput(FixedFields):
    code: Code
    known_at: AwareDatetime
    return20: FiniteFloat | None = None
    return60: FiniteFloat | None = None


class RotationSectorInput(FixedFields):
    code: Code
    name: Name
    primary_index: Code
    indexes: Annotated[tuple[Code, ...], Field(min_length=1, max_length=12)]
    effective_on: date
    known_at: AwareDatetime
    return20: FiniteFloat | None = None
    return60: FiniteFloat | None = None
    slope20: FiniteFloat | None = None
    earnings_growth: FiniteFloat | None = None
    forecast_revision: FiniteFloat | None = None
    intraday20: FiniteFloat | None = None
    overnight20: FiniteFloat | None = None
    breadth20: FiniteFloat | None = None
    persistence: FiniteFloat | None = None
    risk_veto: bool | None = None


class RotationETFInput(FixedFields):
    symbol: ETFCode
    name: Name
    index: Code
    exposure_group: Code
    kind: Literal["domestic_equity_sector", "other"]
    listed_on: date
    mapping_from: date
    known_at: AwareDatetime
    delisted_on: date | None = None
    mapping_until: date | None = None
    tradable: bool | None = None
    amount20: FiniteFloat | None = None
    tracking_error: FiniteFloat | None = None
    premium: FiniteFloat | None = None


class RotationSnapshotInput(FixedFields):
    session: Annotated[int, Field(ge=0)]
    trade_date: date
    as_of: AwareDatetime
    scope: RotationScope
    benchmark: RotationBenchmarkInput
    sectors: Annotated[tuple[RotationSectorInput, ...], Field(min_length=1, max_length=100)]
    products: Annotated[tuple[RotationETFInput, ...], Field(max_length=600)]
    held: Annotated[tuple[ETFCode, ...], Field(max_length=100)] = ()
    market_veto: bool | None = None


class RotationPlan(FixedFields):
    evidence_id: UUID
    primary_version: RotationVersion
    snapshot: RotationSnapshotInput
    policy: RotationPolicyInput = Field(default_factory=RotationPolicyInput)


class RotationSectorRead(FixedFields):
    code: str
    name: str
    index: str | None
    absolute_log20: FiniteFloat | None
    relative_log20: FiniteFloat | None
    relative_log60: FiniteFloat | None
    slope20: FiniteFloat | None
    score: FiniteFloat | None
    rank: int | None
    blockers: tuple[str, ...]
    groups: dict[str, FiniteFloat]


class RotationProductRead(FixedFields):
    symbol: str
    name: str
    index: str | None
    sector: str | None
    exposure_group: str | None
    blockers: tuple[str, ...]
    amount20: FiniteFloat | None
    tracking_error: FiniteFloat | None
    premium: FiniteFloat | None


class RotationHoldingRead(FixedFields):
    symbol: str
    state: Literal["keep", "buffer", "exit_review", "data_review"]
    reasons: tuple[str, ...]


class RotationVersionRead(FixedFields):
    version: RotationVersion
    rebalance_due: bool
    state: RotationState
    market_veto: bool | None
    sectors: tuple[RotationSectorRead, ...]
    holdings: tuple[RotationHoldingRead, ...]
    targets: dict[str, FiniteFloat]


class RotationComparisonRead(FixedFields):
    engine_version: str
    trade_date: date
    scope: RotationScope
    benchmark: str
    products: tuple[RotationProductRead, ...]
    versions: tuple[RotationVersionRead, ...]


class FrozenRotationStudy(FixedFields):
    plan: RotationPlan
    result: RotationComparisonRead


class RotationReview(FixedFields):
    trade_date: date
    scope: RotationScope
    version: RotationVersion
    evidence_id: UUID
    state: RotationState | Literal["source_unavailable"]
    candidate_count: int
    holding_count: int


class RotationStudyDetail(FrozenRotationStudy):
    review: RotationReview
