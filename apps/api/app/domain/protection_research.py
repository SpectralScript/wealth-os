"""持有研究下的退出消融、保护线、组合评估与重新参与契约。"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, FiniteFloat

from app.domain.holding_research import HoldingExecutionRead
from app.domain.leading_momentum import Code, StockCode
from app.domain.leading_momentum_replay import RawPrice
from app.domain.research_judgments import RequiredText
from app.domain.research_projects import ShortText
from app.domain.strategy_applications import FixedFields

Dimension = Literal["midterm", "structure", "relative", "breadth", "fundamental", "feedback"]
Assessment = Literal["positive", "weak", "broken", "unknown"]
Risk = Literal["operating", "liquidity", "systemic", "portfolio"]


class TrailInput(FixedFields):
    activation_r: Annotated[FiniteFloat, Field(ge=0, le=20)]
    atr_multiple: Annotated[FiniteFloat, Field(ge=0.1, le=20)]


class ProtectionPolicy(FixedFields):
    horizon: Annotated[int, Field(ge=1, le=500)]
    atr_period: Annotated[int, Field(ge=2, le=120)]
    risk_limit_r: Annotated[FiniteFloat, Field(gt=0, le=10)]
    trend_sessions: Annotated[int, Field(ge=1, le=10)]
    trend_minimum: Annotated[int, Field(ge=1, le=6)]
    recovery_sessions: Annotated[int, Field(ge=1, le=60)]
    time_edge: Literal["none", "price", "residual"]
    edge_dimensions: Annotated[tuple[Dimension, ...], Field(max_length=6)]
    trend_dimensions: Annotated[tuple[Dimension, ...], Field(min_length=1, max_length=6)]
    trails: Annotated[tuple[TrailInput, ...], Field(min_length=1, max_length=6)]


class ProtectionPreset(FixedFields):
    objective: str
    policy: ProtectionPolicy


class ProtectionCreate(FixedFields):
    title: ShortText
    objective: RequiredText
    policy: ProtectionPolicy


class ProtectionBarInput(FixedFields):
    symbol: StockCode
    day: date
    known_at: AwareDatetime
    high: RawPrice
    low: RawPrice
    close: RawPrice
    source_version: Code
    corporate_action: bool = False


class ProtectionEvidenceInput(FixedFields):
    case_id: Code
    day: date
    known_at: AwareDatetime
    evidence_id: UUID
    dimensions: dict[Dimension, Assessment] = Field(default_factory=dict, max_length=6)
    premises: Assessment = "unknown"
    hard_risks: Annotated[tuple[Risk, ...], Field(max_length=4)] = ()


class ProtectionReplay(FixedFields):
    as_of: AwareDatetime
    evidence_id: UUID
    origin: Literal["synthetic", "project_evidence"]
    bars: Annotated[tuple[ProtectionBarInput, ...], Field(max_length=24000)]
    signals: Annotated[tuple[ProtectionEvidenceInput, ...], Field(max_length=16000)] = ()


class TrailRead(FixedFields):
    previous: FiniteFloat | None
    next_line: FiniteFloat | None
    activated: bool
    breach: bool


class ProtectionDayRead(FixedFields):
    day: date
    state: Literal["H0", "H1", "H2", "H3", "H4"]
    close: FiniteFloat | None
    peak: FiniteFloat | None
    atr: FiniteFloat | None
    close_r: FiniteFloat | None
    giveback: FiniteFloat | None
    price_drawdown: FiniteFloat | None
    trend_streak: int
    price_continuous: bool
    dims: dict[Dimension, Assessment]
    survival: tuple[str, ...]
    edge: tuple[str, ...]
    trend: tuple[str, ...]
    lines: tuple[TrailRead, ...]
    evidence_id: UUID | None = None


class TriggerRead(FixedFields):
    code: Literal["X1", "X2", "X3", "X4"]
    day: date
    reasons: tuple[str, ...]


class ExitOutcomeRead(FixedFields):
    arm: str
    trigger: TriggerRead | None
    execution: HoldingExecutionRead
    gross_r: FiniteFloat | None
    capture: FiniteFloat | None
    giveback: FiniteFloat | None
    price_drawdown: FiniteFloat | None
    recovered: bool | None


class ProtectedCaseRead(FixedFields):
    case_id: str
    symbol: str
    risk_distance: Decimal
    peak_complete: bool
    trace: tuple[ProtectionDayRead, ...]
    outcomes: tuple[ExitOutcomeRead, ...]


class ProtectionEquityRead(FixedFields):
    day: date
    equity: FiniteFloat | None


class ProtectionPortfolioRead(FixedFields):
    covered_sessions: int
    sessions: int
    net_return: FiniteFloat | None
    drawdown: FiniteFloat | None
    tail_loss: FiniteFloat | None
    equity: tuple[ProtectionEquityRead, ...]


class ExitComparisonRead(FixedFields):
    arm: str
    closed: int
    unresolved: int
    early: int
    x1: int
    paired: int
    paired_delta: FiniteFloat | None
    mean_net_return: FiniteFloat | None
    capture: FiniteFloat | None
    giveback: FiniteFloat | None
    recovery_covered: int
    recovery_rate: FiniteFloat | None
    portfolio: ProtectionPortfolioRead


class ProtectionReportRead(FixedFields):
    version: str
    candidate_count: int
    entered: int
    cases: tuple[ProtectedCaseRead, ...]
    comparisons: tuple[ExitComparisonRead, ...]


class ReentryCreate(FixedFields):
    case_id: Code
    arm: Code
    new_study_id: UUID
    new_case_id: Code
    evidence_id: UUID
    pattern: Literal["breakout", "pullback"]
    rationale: RequiredText


class ReentryRead(ReentryCreate):
    id: UUID
    created_at: AwareDatetime
    old_exit_at: AwareDatetime
    new_hypothesis_id: UUID
    confirmed_at: AwareDatetime
    filled_at: AwareDatetime | None
    fill_qty: int
    fee: Decimal | None
    price_difference_cost: Decimal | None
    total_entry_cost: Decimal | None
    source_available: bool


class ProtectionStudyRead(ProtectionCreate):
    id: UUID
    holding_id: UUID
    created_at: AwareDatetime
    evaluated_at: AwareDatetime | None
    evidence_id: UUID | None
    origin: Literal["synthetic", "project_evidence"] | None


class ProtectionDetail(ProtectionStudyRead):
    report: ProtectionReportRead | None
    fingerprint: str | None
    source_available: bool | None
    reentries: tuple[ReentryRead, ...]


class ProtectionPage(FixedFields):
    items: tuple[ProtectionStudyRead, ...]
    next_cursor: UUID | None


class ProtectionPreviewRequest(FixedFields):
    trail: TrailInput
    entry: Annotated[FiniteFloat, Field(gt=0, le=1000000)] = 100
    peak: Annotated[FiniteFloat, Field(gt=0, le=1000000)] = 150
    price: Annotated[FiniteFloat, Field(gt=0, le=1000000)] = 130


class ProfitMeasuresRead(FixedFields):
    peak_gain: FiniteFloat
    current_gain: FiniteFloat
    price_drawdown: FiniteFloat
    giveback: FiniteFloat | None
    retained: FiniteFloat | None


class PreviewPointRead(FixedFields):
    session: int
    close: FiniteFloat
    active_line: FiniteFloat | None
    next_line: FiniteFloat | None
    first_trigger: bool


class ProtectionPreviewRead(FixedFields):
    profit: ProfitMeasuresRead
    simulation: tuple[PreviewPointRead, ...]
