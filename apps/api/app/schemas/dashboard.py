from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.portfolio import PortfolioSummaryRead, PositionRead
from app.schemas.trading import TradingOverviewSummaryRead, TradingTimelineItemRead

DashboardTone = Literal["neutral", "ok", "degraded", "failed"]
DashboardWorkflowStatus = Literal["completed", "action", "waiting", "blocked"]
DashboardWorkflowActionType = Literal["link", "portfolio-setup"]
DashboardWorkflowIconKey = Literal[
    "data",
    "ledger",
    "research",
    "risk",
    "execution",
    "review",
]


class DashboardDatasetRead(BaseModel):
    code: str
    name: str
    status: str
    status_reason: str
    latest_data_at: datetime | None
    open_quality_issue_count: int


class DashboardDataSummaryRead(BaseModel):
    data_item_count: int
    configured_item_count: int
    ready_dataset_count: int
    degraded_dataset_count: int
    failed_dataset_count: int
    open_quality_issue_count: int
    running_job_count: int
    action_href: str
    datasets: list[DashboardDatasetRead] = Field(default_factory=list)


class DashboardResearchSummaryRead(BaseModel):
    market_count: int
    instrument_count: int
    watchlist_item_count: int
    quant_job_count: int
    completed_quant_job_count: int
    running_quant_job_count: int
    quant_action_href: str = "/quant/experiments"


class DashboardSettingsSummaryRead(BaseModel):
    broker_connection_count: int
    emergency_stop_active: bool
    live_trading_enabled: bool
    system_issue_count: int


class DashboardReviewSummaryRead(BaseModel):
    portfolio_id: str
    total_return_rate: Decimal
    open_action_item_count: int
    daily_review_count: int
    trade_count: int
    trade_review_count: int


class DashboardTradingSummaryRead(BaseModel):
    summary: TradingOverviewSummaryRead
    portfolio_summary: PortfolioSummaryRead | None
    positions: list[PositionRead] = Field(default_factory=list)
    risk_summary: dict[str, int] = Field(default_factory=dict)
    timeline: list[TradingTimelineItemRead] = Field(default_factory=list)


class DashboardActionRead(BaseModel):
    title: str
    description: str
    href: str
    tone: DashboardTone
    label: str
    action_label: str


class DashboardVerdictRead(BaseModel):
    tone: DashboardTone
    label: str
    description: str


class DashboardWorkflowStepRead(BaseModel):
    key: str
    title: str
    description: str
    evidence: str
    href: str
    icon_key: DashboardWorkflowIconKey
    status: DashboardWorkflowStatus
    status_label: str
    action_label: str | None = None
    action_type: DashboardWorkflowActionType = "link"
    is_current: bool = False


class DashboardWorkflowRead(BaseModel):
    completed_count: int
    total_count: int
    current_step: DashboardWorkflowStepRead | None
    steps: list[DashboardWorkflowStepRead]


class DashboardProjectionRead(BaseModel):
    as_of: datetime
    trading: DashboardTradingSummaryRead
    data: DashboardDataSummaryRead
    research: DashboardResearchSummaryRead
    settings: DashboardSettingsSummaryRead
    review: DashboardReviewSummaryRead | None
    verdict: DashboardVerdictRead
    priority_items: list[DashboardActionRead]
    workflow: DashboardWorkflowRead
    findings: list[str] = Field(default_factory=list)
