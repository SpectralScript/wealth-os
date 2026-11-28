"""策略认证的冻结协议、验真材料和研究报告。"""

from datetime import date
from typing import Annotated, Literal, Self, get_args
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat, model_validator

from app.domain.research_judgments import RequiredText
from app.domain.research_projects import ShortText
from app.domain.strategy_applications import FixedFields
from app.domain.strategy_routing import SubStrategyCode
from app.domain.strategy_versions import Hash, Identifier, ParameterValue

CertificationLevel = Literal["L0", "L1", "L2", "L3", "L4", "L5", "L6"]
Criterion = Literal[
    "net_edge",
    "benchmark",
    "risk_adjusted",
    "stability",
    "multiplicity",
    "cost_stress",
    "concentration",
    "independent_confirmation",
]
CRITERIA: tuple[Criterion, ...] = get_args(Criterion)
TrialRole = Literal[
    "primary", "benchmark", "risk_benchmark", "neighbor", "ablation", "interaction", "cost_stress"
]
DataKind = Literal[
    "security_master",
    "raw_prices",
    "adjusted_prices",
    "total_return_benchmark",
    "executability",
    "corporate_actions",
    "rules",
    "financials",
    "forecasts",
    "sector_membership",
    "theme_membership",
    "events",
    "etf_listing",
    "intraday",
]
COMMON_DATA: frozenset[DataKind] = frozenset(
    (
        "security_master",
        "raw_prices",
        "adjusted_prices",
        "total_return_benchmark",
        "executability",
        "corporate_actions",
        "rules",
    )
)
FAMILY_DATA: dict[str, frozenset[DataKind]] = {
    "A": frozenset(("financials", "events")),
    "B": frozenset(("sector_membership", "etf_listing")),
    "C": frozenset(("sector_membership",)),
    "D": frozenset(("sector_membership", "etf_listing")),
    "E": frozenset(("sector_membership",)),
    "F": frozenset(("theme_membership", "events", "intraday")),
}
Ratio = Annotated[FiniteFloat, Field(ge=0, le=1)]
DailyReturn = Annotated[FiniteFloat, Field(ge=-1, le=1)]
Nonnegative = Annotated[FiniteFloat, Field(ge=0, le=1000)]
OrderQuantity = Annotated[int, Field(strict=True, ge=0, le=10**12)]


class CertificationWindow(FixedFields):
    start: date
    end: date


class CertificationFold(FixedFields):
    train: CertificationWindow
    validation: CertificationWindow
    test: CertificationWindow


class CertificationTrial(FixedFields):
    code: Identifier
    role: TrialRole
    description: ShortText
    comparison_version_id: UUID | None = None
    parameter_overrides: dict[Identifier, ParameterValue] = Field(
        default_factory=dict, max_length=24
    )


class CertificationPolicy(FixedFields):
    horizon: Annotated[int, Field(strict=True, ge=1, le=500)]
    embargo: Annotated[int, Field(strict=True, ge=0, le=120)]
    minimum_sessions: Annotated[int, Field(strict=True, ge=20, le=250)]
    minimum_trades: Annotated[int, Field(strict=True, ge=2, le=100000)]
    minimum_daily_net: Annotated[FiniteFloat, Field(gt=0, le=1)]
    minimum_daily_excess: DailyReturn
    minimum_daily_risk_excess: DailyReturn
    maximum_drawdown: Annotated[FiniteFloat, Field(gt=0, le=1)]
    alpha: Annotated[FiniteFloat, Field(gt=0, lt=0.5)]
    block: Annotated[int, Field(strict=True, ge=2, le=120)]
    resamples: Annotated[int, Field(strict=True, ge=199, le=4999)]
    minimum_neighbor_fraction: Annotated[FiniteFloat, Field(gt=0, le=1)]
    maximum_top_trade_fraction: Annotated[FiniteFloat, Field(gt=0, le=1)]
    top_trades: Annotated[int, Field(strict=True, ge=1, le=100)]
    extra_cost_bps: Annotated[FiniteFloat, Field(gt=0, le=1000)]
    annual_risk_free: DailyReturn
    seed: Annotated[int, Field(strict=True, ge=0, le=2**32 - 1)]
    objective: Literal["incremental_return", "risk_reduction"]
    minimum_drawdown_improvement: Ratio
    maximum_risk_vol_gap: Ratio


class CertificationPlan(FixedFields):
    project_id: UUID
    sub_strategy: SubStrategyCode
    objective: RequiredText
    benchmark: ShortText
    risk_benchmark: ShortText
    universe: RequiredText
    validation_type: Literal["historical_research", "prospective"]
    calendar_exchange: Literal["SSE", "SZSE", "BSE"] = "SSE"
    external_evidence_id: UUID | None = None
    calendar: Annotated[tuple[date, ...], Field(min_length=80, max_length=3500)]
    folds: Annotated[tuple[CertificationFold, ...], Field(min_length=2, max_length=12)]
    holdout: CertificationWindow
    forward: CertificationWindow
    trials: Annotated[tuple[CertificationTrial, ...], Field(min_length=7, max_length=16)]
    required_data: Annotated[tuple[DataKind, ...], Field(max_length=14)] = ()
    policy: CertificationPolicy

    @model_validator(mode="after")
    def distinct_inputs(self) -> Self:
        if self.benchmark == self.risk_benchmark:
            raise ValueError("简单基准和风险匹配基准须分别定义。")
        if len(self.required_data) != len(set(self.required_data)):
            raise ValueError("请勿重复登记数据类别。")
        return self


class CertificationDay(FixedFields):
    day: date
    net: DailyReturn
    turnover: Nonnegative | None = None
    cash_weight: Ratio | None = None
    cost_rate: Ratio | None = None
    requested: OrderQuantity | None = None
    filled: OrderQuantity | None = None


class CertificationTrade(FixedFields):
    entry_day: date
    exit_day: date
    net: Annotated[FiniteFloat, Field(ge=-1, le=5000)]
    mfe: Nonnegative | None = None
    mae: Nonnegative | None = None
    industry: ShortText | None = None
    regime: ShortText | None = None
    net_pnl: Annotated[FiniteFloat, Field(ge=-(10**15), le=10**15)] | None = None


class CertificationStamp(FixedFields):
    kind: DataKind
    locator: ShortText
    observation_at: AwareDatetime
    published_at: AwareDatetime | None = None
    available_at: AwareDatetime
    ingested_at: AwareDatetime
    revision_at: AwareDatetime | None = None
    decision_at: AwareDatetime
    active_from: date | None = None
    history: Literal["historical", "current_only"]
    evidence_id: UUID | None = None


class CertificationReceipt(FixedFields):
    trial: Identifier
    segment: Identifier
    evidence_id: UUID


class CertificationSubmission(FixedFields):
    origin: Literal["synthetic", "research_replay", "managed"]
    calendar_reference_id: UUID | None = None
    trials: Annotated[
        dict[Identifier, Annotated[tuple[CertificationDay, ...], Field(max_length=2000)]],
        Field(max_length=16),
    ]
    trades: Annotated[tuple[CertificationTrade, ...], Field(max_length=6000)] = ()
    stamps: Annotated[tuple[CertificationStamp, ...], Field(max_length=600)] = ()
    receipts: Annotated[tuple[CertificationReceipt, ...], Field(max_length=224)] = ()
    support: dict[Criterion, UUID] = Field(default_factory=dict, max_length=8)

    @model_validator(mode="after")
    def distinct_receipts(self) -> Self:
        if len({(row.trial, row.segment) for row in self.receipts}) != len(self.receipts):
            raise ValueError("每个比较组在同一窗口只绑定一份完整归档。")
        if len(set(self.support.values())) != len(self.support):
            raise ValueError("请为每项硬性审查提供独立的已批准结论。")
        return self


class CertificationCheck(FixedFields):
    code: Criterion
    passed: bool
    observed: FiniteFloat | None
    threshold: FiniteFloat | None
    reason: str


class CertificationSegment(FixedFields):
    code: str
    sessions: int
    cumulative: FiniteFloat
    annualized: FiniteFloat
    mean_net: FiniteFloat
    benchmark_excess: FiniteFloat
    risk_matched_excess: FiniteFloat
    benchmark_drawdown_improvement: FiniteFloat
    risk_vol_gap: FiniteFloat
    max_drawdown: FiniteFloat
    volatility: FiniteFloat
    expected_shortfall: FiniteFloat
    sharpe: FiniteFloat | None
    sortino: FiniteFloat | None
    calmar: FiniteFloat | None
    market_beta: FiniteFloat | None
    cost_rate_sum: FiniteFloat | None
    mean_turnover: FiniteFloat | None
    mean_cash_weight: FiniteFloat | None
    fill_ratio: FiniteFloat | None


class CertificationPath(FixedFields):
    code: str
    segments: tuple[CertificationSegment, ...]
    adjusted_p: FiniteFloat | None


class CertificationTradeBucket(FixedFields):
    count: int
    mean_net: FiniteFloat


class CertificationTradeStats(FixedFields):
    count: int
    win_rate: FiniteFloat | None
    payoff: FiniteFloat | None
    profit_factor: FiniteFloat | None
    mean_net: FiniteFloat | None
    lower_mean_net: FiniteFloat | None
    top_gain_fraction: FiniteFloat | None
    mean_mfe: FiniteFloat | None
    mean_mae: FiniteFloat | None
    mean_held_sessions: FiniteFloat | None
    breakdown: dict[str, dict[str, CertificationTradeBucket]]


class CertificationReport(FixedFields):
    model_version: str
    paths: tuple[CertificationPath, ...]
    checks: tuple[CertificationCheck, ...]
    trades: CertificationTradeStats
    point_in_time_issues: tuple[str, ...]
    net_lower: FiniteFloat | None
    net_upper: FiniteFloat | None


class CertificationRegistration(FixedFields):
    strategy_version_id: UUID
    artifact_id: Hash
    plan_hash: Hash
    registered_at: AwareDatetime
    study: CertificationPlan
    parameter_hashes: dict[str, Hash]
    artifact_ids: dict[str, Hash]
    version_ids: dict[str, UUID]


class CertificationCalendarEvidence(FixedFields):
    reference_id: UUID
    version_id: str
    query_hashes: tuple[str, ...]


class CertificationFinding(FixedFields):
    origin: Literal["synthetic", "research_replay", "managed"]
    recorded_at: AwareDatetime
    input_hash: Hash
    source_identity: Hash
    report: CertificationReport
    calendar_evidence: CertificationCalendarEvidence | None = None


class StrategyCertificationRead(FixedFields):
    can_manage: bool
    level: CertificationLevel
    l6_ready: bool
    external_evidence_available: bool
    registration: CertificationRegistration | None
    finding: CertificationFinding | None
    blockers: tuple[str, ...]


class CertificationExport(FixedFields):
    registration: CertificationRegistration
    finding: CertificationFinding
    submission: CertificationSubmission
