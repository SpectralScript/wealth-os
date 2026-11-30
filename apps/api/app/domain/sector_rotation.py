"""行业轮动研究方案、冻结截面和结果契约。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.strategy_applications import FixedFields

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
ETFCode = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ)$")]
RotationVersion = Literal["B-V0", "B-V1", "B-V2", "B-V3", "B-V4", "B-V5", "B-V6", "B-V7", "B-V8"]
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
    profile: Literal["legacy", "b_core"] | None = None
    confirmation: Literal["none", "breakout", "pullback"] | None = None
    allocation: Literal["equal", "inverse_volatility"] | None = None


class RotationBenchmarkInput(FixedFields):
    code: Code
    known_at: AwareDatetime
    return20: FiniteFloat | None = None
    return60: FiniteFloat | None = None
    price_basis: Literal["price", "total_return"] | None = None
    rank_stability: Annotated[FiniteFloat, Field(ge=-1, le=1)] | None = None
    close: Annotated[FiniteFloat, Field(gt=0)] | None = None


class RotationIndexBarInput(FixedFields):
    session: Annotated[int, Field(ge=0)]
    trade_date: date
    known_at: AwareDatetime
    open: Annotated[FiniteFloat, Field(gt=0)]
    high: Annotated[FiniteFloat, Field(gt=0)]
    low: Annotated[FiniteFloat, Field(gt=0)]
    close: Annotated[FiniteFloat, Field(gt=0)]


class RotationIndexSourceInput(FixedFields):
    code: Code
    source_version: Code
    bars: Annotated[tuple[RotationIndexBarInput, ...], Field(min_length=1, max_length=150)]


class RotationMarketPointInput(FixedFields):
    session: Annotated[int, Field(ge=0)]
    trade_date: date
    known_at: AwareDatetime
    close: Annotated[FiniteFloat, Field(gt=0)]
    ma60: Annotated[FiniteFloat, Field(gt=0)]
    return20: Annotated[FiniteFloat, Field(gt=-1)]
    breadth20: Annotated[FiniteFloat, Field(ge=0, le=1)]


class RotationExposurePairInput(FixedFields):
    left: ETFCode
    right: ETFCode
    known_at: AwareDatetime
    overlap: Annotated[FiniteFloat, Field(ge=0, le=1)] | None = None
    correlation60: Annotated[FiniteFloat, Field(ge=-1, le=1)] | None = None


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
    close: FiniteFloat | None = None
    ma20: FiniteFloat | None = None
    atr20: FiniteFloat | None = None
    prior_high20: FiniteFloat | None = None
    prior_high3: FiniteFloat | None = None
    pullback_distance_atr: FiniteFloat | None = None
    breadth_change5: FiniteFloat | None = None
    revision_breadth30: FiniteFloat | None = None
    below_ma20_sessions: Annotated[int, Field(ge=0)] | None = None
    relative10: FiniteFloat | None = None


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
    listing_sessions: Annotated[int, Field(ge=0)] | None = None
    index_sessions: Annotated[int, Field(ge=0)] | None = None
    aum: FiniteFloat | None = None
    volatility20: FiniteFloat | None = None
    constituent_weights: Annotated[dict[Code, FiniteFloat], Field(max_length=1_000)] | None = None
    constituents_known_at: AwareDatetime | None = None
    close: FiniteFloat | None = None
    high: FiniteFloat | None = None
    atr20: FiniteFloat | None = None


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
    market_window: Annotated[tuple[RotationMarketPointInput, ...], Field(max_length=20)] = ()
    exposure_pairs: Annotated[tuple[RotationExposurePairInput, ...], Field(max_length=4_950)] = ()
    index_sources: Annotated[tuple[RotationIndexSourceInput, ...], Field(max_length=200)] = ()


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
    absolute20: FiniteFloat | None = None
    relative20: FiniteFloat | None = None
    relative60: FiniteFloat | None = None
    breadth20: FiniteFloat | None = None
    extension: FiniteFloat | None = None
    rule_codes: tuple[str, ...] = ()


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
    aum: FiniteFloat | None = None
    listing_sessions: int | None = None
    index_sessions: int | None = None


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
    blockers: tuple[str, ...] = ()


class RotationMarketRead(FixedFields):
    veto: bool | None
    breadth20: FiniteFloat | None
    return20: FiniteFloat | None
    positive_sectors: int
    observed_sectors: int
    dispersion20: FiniteFloat | None
    rank_stability: FiniteFloat | None


class RotationTrendPointRead(FixedFields):
    day: date
    industry: FiniteFloat
    market: FiniteFloat


class RotationComparisonRead(FixedFields):
    engine_version: str
    trade_date: date
    scope: RotationScope
    benchmark: str
    products: tuple[RotationProductRead, ...]
    versions: tuple[RotationVersionRead, ...]
    market: RotationMarketRead | None = None
    benchmark_basis: str | None = None
    trend_paths: dict[str, tuple[RotationTrendPointRead, ...]] = Field(default_factory=dict)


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
    profile: Literal["legacy", "b_core"] | None = None


class RotationStudyDetail(FrozenRotationStudy):
    review: RotationReview
