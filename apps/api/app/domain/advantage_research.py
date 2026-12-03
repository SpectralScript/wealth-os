"""统一因子与条件优势的工作台契约。"""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, StringConstraints

from app.domain.leading_momentum import Code
from app.domain.research_projects import ShortText
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_routing import SubStrategyCode

Role = Literal["alpha", "state", "timing", "risk", "management"]
Regime = Literal["M0", "M1", "M2", "M3", "M4", "M5", "M6"]
Design = Literal["retrospective_holdout", "prospective"]
EdgeValidationStatus = Literal[
    "insufficient", "historical_holdout", "prospective", "synthetic", "source_unavailable"
]
Count = Annotated[int, Field(ge=0, le=100000)]
ProtocolDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)
]


class AtlasFactorCardRead(FixedFields):
    code: str
    name: str
    group: str
    role: Role
    strategies: tuple[str, ...]
    calculation_version: str
    calculation: str
    binding: Literal["registered", "library", "specification", "research_output"]
    definition_ids: tuple[str, ...]
    direction: str
    parameters: tuple[str, ...]
    data_source: str
    time_eligibility: str
    missing_policy: str
    universe: str
    hypothesis: str
    failure: str
    evidence: dict[str, str]
    category_code: str | None = None


class ResearchFactorRange(FixedFields):
    code: Code
    lower: FiniteFloat | None = None
    upper: FiniteFloat | None = None


class AdvantagePlan(FixedFields):
    kind: Literal["factor", "edge"]
    horizon: Annotated[int, Field(ge=1, le=250)]
    start: date
    validation_start: date
    end: date
    benchmark: ShortText
    universe: ProtocolDescription
    execution: ProtocolDescription
    costs: ProtocolDescription
    parameters: ProtocolDescription
    factor: Code | None = None
    strategy: SubStrategyCode | None = None
    regime: Regime | None = None
    conditions: Annotated[tuple[ResearchFactorRange, ...], Field(max_length=4)] = ()
    parameter_variants: Annotated[tuple[Code, ...], Field(min_length=1, max_length=5)] = ("base",)
    direction: Literal[-1, 1] = 1
    minimum_clusters: Annotated[int, Field(ge=4, le=50)] = 8
    health_window: Annotated[int, Field(ge=5, le=60)] = 5


class AdvantageStudyCreate(FixedFields):
    title: ShortText
    design: Design
    plan: AdvantagePlan


class FactorSampleInput(FixedFields):
    security: Code
    at: AwareDatetime
    feature_known_at: AwareDatetime
    exit_on: date
    label_known_at: AwareDatetime | None
    regime: Regime
    parameter: Code = "base"
    value: FiniteFloat | None
    gross_return: FiniteFloat | None
    net_return: FiniteFloat | None
    benchmark_return: FiniteFloat | None
    industry: Code | None
    market_cap: FiniteFloat | None


class EdgeSampleInput(FixedFields):
    event: Code
    strategy: SubStrategyCode
    regime: Regime
    at: AwareDatetime
    conditions_known_at: AwareDatetime
    exit_on: date
    outcome_known_at: AwareDatetime | None
    theme: Code
    cycle: Code
    values: Annotated[dict[Code, FiniteFloat | None], Field(max_length=12)] = Field(
        default_factory=dict
    )
    net_return: FiniteFloat | None
    benchmark_return: FiniteFloat | None
    occupied_sessions: Annotated[int, Field(ge=0, le=250)] | None
    cash: bool = False


class HealthSessionInput(FixedFields):
    day: date
    known_at: AwareDatetime
    strategy: SubStrategyCode
    regime: Regime
    regime_known_on: date
    net_return: FiniteFloat | None
    rank_ic: FiniteFloat | None = None
    signals: Count
    attempted: Count
    fills: Count
    breakouts: Count
    false_breakouts: Count
    slippage_bps: FiniteFloat | None = None


class PortfolioSessionInput(FixedFields):
    day: date
    known_at: AwareDatetime
    net_return: FiniteFloat
    cash_weight: FiniteFloat
    allocations: dict[str, FiniteFloat]
    contributions: dict[str, FiniteFloat]


class AdvantageStudyRunInput(FixedFields):
    evidence_id: UUID
    origin: Literal["project_evidence", "synthetic"]
    as_of: AwareDatetime
    calendar: Annotated[tuple[date, ...], Field(min_length=2, max_length=2500)]
    factors: Annotated[tuple[FactorSampleInput, ...], Field(max_length=30000)] = ()
    events: Annotated[tuple[EdgeSampleInput, ...], Field(max_length=12000)] = ()
    health: Annotated[tuple[HealthSessionInput, ...], Field(max_length=2500)] = ()
    portfolio: Annotated[tuple[PortfolioSessionInput, ...], Field(max_length=1500)] = ()


class AtlasFactorSectionRead(FixedFields):
    day: date
    regime: str
    rank_ic: FiniteFloat | None
    members: int
    top_members: int
    net_long: FiniteFloat | None
    excess: FiniteFloat | None


class AtlasFactorSliceRead(FixedFields):
    sample: str
    parameter: str
    control: str
    regime: str | None
    rows: int
    pairs: int
    rank_ic: FiniteFloat | None
    rank_icir: FiniteFloat | None
    ic_sections: int
    groups: dict[str, FiniteFloat | None]
    monotonicity: FiniteFloat | None
    top_net_mean: FiniteFloat | None
    top_excess_mean: FiniteFloat | None
    top_complete_sections: int
    excluded_neutral_sections: int
    sections: tuple[AtlasFactorSectionRead, ...]


class AtlasFactorStudyRead(FixedFields):
    factor: str
    slices: tuple[AtlasFactorSliceRead, ...]
    embargoed_rows: int


class EdgeReturnBinRead(FixedFields):
    lower: FiniteFloat | None
    upper: FiniteFloat | None
    count: int


class EdgeClustersRead(FixedFields):
    dates: int
    overlap_blocks: int
    themes: int
    cycles: int
    dependent_blocks: int
    largest_theme_share: FiniteFloat | None
    effective_count: FiniteFloat
    confidence_lower: FiniteFloat | None
    confidence_upper: FiniteFloat | None
    confidence_state: Literal["insufficient", "positive", "negative", "uncertain"]


class EdgeDistributionSampleRead(FixedFields):
    sample: str
    matched: int
    known_outcomes: int
    cash: int
    net_expectancy: FiniteFloat | None
    benchmark_increment: FiniteFloat | None
    benchmark_pairs: int
    positive_ratio: FiniteFloat | None
    avg_win: FiniteFloat | None
    avg_loss: FiniteFloat | None
    occupied_mean: FiniteFloat | None
    payoff: FiniteFloat | None
    tail_loss: FiniteFloat | None
    histogram: tuple[EdgeReturnBinRead, ...]
    clusters: EdgeClustersRead
    median_net_return: FiniteFloat | None = None
    return_quantile_10: FiniteFloat | None = None
    return_quantile_90: FiniteFloat | None = None


class EdgeDistributionRead(FixedFields):
    supplied: int
    unmatched: int
    missing_conditions: int
    embargoed: int
    reference: EdgeDistributionSampleRead
    validation: EdgeDistributionSampleRead


HealthStatus = Literal["insufficient", "normal", "watch", "pause", "review"]


class EdgeHealthPointRead(FixedFields):
    start: date
    end: date
    status: HealthStatus
    historical_blocks: int
    measured_sessions: int
    net_ev: FiniteFloat | None
    percentile: FiniteFloat | None
    rolling_rank_ic: FiniteFloat | None
    payoff: FiniteFloat | None
    false_breakout_rate: FiniteFloat | None
    signals_per_session: FiniteFloat | None
    fill_rate: FiniteFloat | None
    slippage_bps: FiniteFloat | None
    tail_loss: FiniteFloat | None
    regimes: dict[str, int]


class EdgeHealthRead(FixedFields):
    state: HealthStatus
    reference_ev: FiniteFloat | None
    window_sessions: int
    windows: tuple[EdgeHealthPointRead, ...]


class EdgeEquityRead(FixedFields):
    day: date
    equity: FiniteFloat
    cash_weight: FiniteFloat


class EdgeContributionRead(FixedFields):
    strategy: str
    mean_allocation: FiniteFloat
    active_days: int
    mean_contribution: FiniteFloat


class EdgeContributionCorrelationRead(FixedFields):
    left: str
    right: str
    correlation: FiniteFloat | None


class EdgePortfolioRead(FixedFields):
    state: Literal["complete", "incomplete"]
    missing_sessions: int
    net_return: FiniteFloat | None
    drawdown: FiniteFloat | None
    mean_cash_weight: FiniteFloat | None
    equity: tuple[EdgeEquityRead, ...]
    strategy: tuple[EdgeContributionRead, ...]
    correlations: tuple[EdgeContributionCorrelationRead, ...]


class AdvantageReportRead(FixedFields):
    version: str
    factor: AtlasFactorStudyRead | None
    edge: EdgeDistributionRead | None
    health: EdgeHealthRead | None
    portfolio: EdgePortfolioRead | None


class AdvantageStudyRead(AdvantageStudyCreate):
    id: UUID
    created_at: AwareDatetime
    evaluated_at: AwareDatetime | None
    fingerprint: str | None
    evidence_id: UUID | None
    origin: Literal["project_evidence", "synthetic"] | None
    source_available: bool | None


class AdvantageStudyDetail(AdvantageStudyRead):
    report: AdvantageReportRead | None
    edge_estimate: "EdgeEstimateRead | None" = None


class EdgeEstimateRead(FixedFields):
    as_of: AwareDatetime
    strategy: SubStrategyCode | None
    strategy_version: UUID | None = None
    regime: Regime | None
    horizon: int
    sample_count: int
    known_outcome_count: int
    effective_sample_count: FiniteFloat | None
    mean_net_return: FiniteFloat | None
    median_net_return: FiniteFloat | None
    positive_return_ratio: FiniteFloat | None
    return_quantile_10: FiniteFloat | None
    return_quantile_90: FiniteFloat | None
    confidence_lower: FiniteFloat | None
    confidence_upper: FiniteFloat | None
    benchmark_excess_return: FiniteFloat | None
    transaction_cost_model: str
    certification_level: Literal["L0", "L1", "L2", "L3", "L4", "L5", "L6"] | None = None
    validation_status: EdgeValidationStatus
    calculation_version: str
    input_fingerprint: str | None


class AdvantageStudyPage(FixedFields):
    items: list[AdvantageStudyRead]
    next_cursor: UUID | None
