"""基本面研究输入及冻结结果。量化计算由 WealthQuant 提供。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.domain.strategy_applications import FixedFields

Amount = Annotated[Decimal, Field(max_digits=20, decimal_places=8)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Basis = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
AShareSymbol = Annotated[str, StringConstraints(pattern=r"^\d{6}\.(SH|SZ|BJ)$")]
Experiment = Literal["A1-V0", "A1-V1", "A1-V2", "A1-V3", "A1-V4", "A1-V5"]
Control = Literal["industry_hold", "trend", "fundamental_only", "complete", "fixed_dynamic_exit"]
IndustryPhase = Literal["concept", "commercial_validation", "early_adoption", "scaling", "mature"]
Chain = Literal[
    "driver", "commercialization", "supply_demand", "profit", "expectations", "price_trend"
]
Dimension = Literal["demand", "supply", "pricing", "competition", "realization", "market_pricing"]
ExitRule = Literal["industry", "business", "expectations", "valuation", "price"]

A1_EXPERIMENTS: dict[Experiment, str] = {
    "A1-V0": "SUE 分组与未来收益",
    "A1-V1": "SUE 多头组合",
    "A1-V2": "加入公告后行业超额确认",
    "A1-V3": "加入公告异常隔夜收益",
    "A1-V4": "加入盈利质量过滤",
    "A1-V5": "加入市场环境及退出规则",
}
A2_CONTROLS: dict[Control, str] = {
    "industry_hold": "行业指数长期持有",
    "trend": "普通中期趋势策略",
    "fundamental_only": "基本面筛选组",
    "complete": "完整 A2 策略",
    "fixed_dynamic_exit": "固定持有与动态退出",
}


class A1DisclosureInput(FixedFields):
    disclosure_id: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    published_at: AwareDatetime
    known_at: AwareDatetime
    kind: Literal["forecast", "express", "statement"]
    material: bool
    evidence_id: UUID
    eps: Amount | None = None
    basis: Basis
    form: Literal["quarter", "cumulative", "annual"]


class A1EPSInput(FixedFields):
    period: date
    value: Amount
    known_at: AwareDatetime
    basis: Basis
    evidence_id: UUID


class A1SessionInput(FixedFields):
    open_at: AwareDatetime
    close_at: AwareDatetime
    price_known_at: AwareDatetime | None = None
    stock_return: Amount | None = None
    industry_return: Amount | None = None
    stock_overnight: Amount | None = None
    industry_overnight: Amount | None = None
    evidence_id: UUID | None = None


class A1QualityInput(FixedFields):
    evidence_id: UUID
    sector_specific: bool = False
    cash_flow: Amount | None = None
    net_profit: Amount | None = None
    recurring_profit: Amount | None = None
    receivables: Amount | None = None
    prior_receivables: Amount | None = None
    inventory: Amount | None = None
    prior_inventory: Amount | None = None
    gross_margin: Amount | None = None
    prior_gross_margin: Amount | None = None
    roic: Amount | None = None
    prior_roic: Amount | None = None


class A1CohortInput(FixedFields):
    evidence_id: UUID
    known_at: AwareDatetime
    peer_scores: Annotated[dict[AShareSymbol, Amount], Field(min_length=4, max_length=5999)]


class A1ResearchPlan(FixedFields):
    mode: Literal["A1"]
    experiment: Experiment
    symbol: AShareSymbol
    period: date
    as_of: AwareDatetime
    industry_benchmark: Basis
    market_evidence_id: UUID | None = None
    governance_evidence_id: UUID | None = None
    liquidity_evidence_id: UUID | None = None
    cohort: A1CohortInput | None = None
    disclosures: Annotated[tuple[A1DisclosureInput, ...], Field(min_length=1, max_length=12)]
    quarters: Annotated[tuple[A1EPSInput, ...], Field(max_length=32)] = ()
    sessions: Annotated[tuple[A1SessionInput, ...], Field(max_length=65)] = ()
    expected_quarter: A1EPSInput | None = None
    alternate_scale: Annotated[Amount, Field(gt=0)] | None = None
    alternate_scale_evidence_id: UUID | None = None
    annual_forecasts: (
        Annotated[tuple[A1EPSInput, ...], Field(min_length=2, max_length=2)] | None
    ) = None
    quality: A1QualityInput | None = None


class A2ChainInput(FixedFields):
    measurement: Text
    support_id: UUID | None = None
    oppose_id: UUID | None = None


class A2ConfirmationInput(FixedFields):
    metric: Literal[
        "sector_rs60",
        "sector_slope60",
        "weekly_breakout13",
        "stock_slope60",
        "earnings_revision",
        "sector_breadth60",
    ]
    evidence_id: UUID


class A2ResearchPlan(FixedFields):
    mode: Literal["A2"]
    as_of: AwareDatetime
    control: Control
    industry_phase: IndustryPhase | None = None
    links: dict[Chain, A2ChainInput] = Field(default_factory=dict)
    dimensions: dict[Dimension, Text] = Field(default_factory=dict)
    exit_rules: dict[ExitRule, Text] = Field(default_factory=dict)
    confirmations: Annotated[tuple[A2ConfirmationInput, ...], Field(max_length=6)] = ()


FundamentalPlan = Annotated[A1ResearchPlan | A2ResearchPlan, Field(discriminator="mode")]


class EarningsEventRead(FixedFields):
    first_disclosure_id: str | None
    disclosure_status: Literal["selected", "missing", "conflict"]
    later_material_disclosures: int
    event_available_at: AwareDatetime | None
    surprise: Decimal | None
    surprise_basis: Literal["expected_eps", "alternate_scale"] | None
    sue: Decimal | None
    sue_observations: int
    forecast_revision: Decimal | None
    abnormal_overnight: Decimal | None
    reaction_close_at: AwareDatetime | None
    reaction_excess_return: Decimal | None
    confirmation: Literal["pending", "confirmed", "unconfirmed"]
    signal_known_at: AwareDatetime | None
    next_session_open_at: AwareDatetime | None
    feedback_car: dict[int, Decimal | None]
    holding_windows: tuple[int, ...] = ()
    cohort_size: int | None = None
    top_sue_quintile: bool | None = None


class OperatingQualityRead(FixedFields):
    cash_flow_to_profit: Decimal | None
    recurring_profit: Decimal | None
    receivables_growth: Decimal | None
    inventory_growth: Decimal | None
    gross_margin_change: Decimal | None
    roic_change: Decimal | None


class FrozenFundamentalResearch(FixedFields):
    plan: FundamentalPlan
    earnings: EarningsEventRead | None = None
    quality: OperatingQualityRead | None = None
    event_key: str | None = None


class FundamentalReview(FixedFields):
    mode: Literal["A1", "A2"]
    state: Literal["collecting", "contested", "paper_tracking", "research_review"]
    method: str
    method_code: Experiment | Control
    blockers: list[str]
    links: dict[Chain, Literal["pending", "supported", "contested"]] = Field(default_factory=dict)
