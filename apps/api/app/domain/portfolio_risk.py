"""冻结的组合风险业务口径、技术结果视图与人工例外。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from app.domain.portfolio_opening import Memo, OpeningFields

PRICE_ITEM = "cn_a_daily_bars"
CALENDAR_ITEM = "cn_a_trade_calendar"
RETURN_SESSIONS = 20
ANNUALIZATION = 252
CASH_ASSET = "__cash__"
Id = Annotated[str, Field(min_length=1, max_length=36)]
Rate = Annotated[Decimal, Field(gt=0, le=1, decimal_places=6)]


class RiskLimits(OpeningFields):
    single_security_weight: Rate
    annualized_volatility: Rate


class PortfolioRiskAssessmentCreate(OpeningFields):
    portfolio_id: Id
    account_id: Id
    valuation_id: Id
    price_reference_id: Id
    calendar_reference_id: Id
    limits: RiskLimits


class RiskDataEvidence(OpeningFields):
    version_id: str
    query_hash: str | None = None


class RiskHistoryEvidence(OpeningFields):
    calendar: RiskDataEvidence
    prices: RiskDataEvidence
    exchange: str
    sessions: list[date]
    known_at_cutoff: datetime
    source_identity: str


class RiskBlocker(OpeningFields):
    code: str
    message: str


class RiskExposure(OpeningFields):
    instrument_id: str
    symbol: str
    weight: Decimal
    market_value: Decimal


class PortfolioRiskInput(OpeningFields):
    policy: Literal["raw_close_20_sessions_v1"] = "raw_close_20_sessions_v1"
    request: PortfolioRiskAssessmentCreate
    valued_at: datetime
    valuation_hash: str
    checkpoint_id: str
    exposures: list[RiskExposure]
    history: RiskHistoryEvidence | None = None
    blocker: RiskBlocker | None = None


class PortfolioRiskNative(OpeningFields):
    daily_variance: float
    annualized_volatility: float
    daily_var_95: float
    daily_expected_shortfall_95: float
    concentration_hhi: float
    variance_contributions: dict[str, float]


class PortfolioRiskBreach(OpeningFields):
    metric: Literal["single_security_weight", "annualized_volatility"]
    observed: Decimal
    limit: Decimal
    instrument_id: str | None = None


class RiskExceptionCreate(OpeningFields):
    reason: Memo
    duration_days: Annotated[int, Field(strict=True, ge=1, le=30)]
    result_hash: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]


class RiskExceptionRead(RiskExceptionCreate):
    id: str
    approved_by: str
    approved_at: datetime
    expires_at: datetime


class PortfolioRiskSummary(OpeningFields):
    id: str
    created_at: datetime
    valuation_id: str
    valued_at: datetime


class PortfolioRiskListEntry(PortfolioRiskSummary):
    history_metrics: PortfolioRiskNative | None = None
    history_exposures: list[RiskExposure] | None = None


class PortfolioRiskRead(PortfolioRiskSummary):
    inputs: PortfolioRiskInput
    run_id: str | None = None
    run_status: str | None = None
    coverage: Literal["pending", "partial", "ready", "failed"]
    decision: Literal["blocked", "within_limits", "review_required", "exception_active"]
    is_current: bool
    result_hash: str | None = None
    technical: PortfolioRiskNative | None = None
    breaches: list[PortfolioRiskBreach]
    exception: RiskExceptionRead | None = None


class PortfolioRiskList(OpeningFields):
    items: list[PortfolioRiskListEntry]
    next_cursor: str | None = None
