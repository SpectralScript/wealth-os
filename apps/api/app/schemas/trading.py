from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.broker import BrokerStatusRead, ReconciliationRunRead
from app.schemas.corporate_action import CorporateActionEntitlementRead
from app.schemas.datahub import DataQualityIssueRead
from app.schemas.order import OrderPlanRead, OrderRead, TradeRead
from app.schemas.portfolio import (
    PortfolioRead,
    PortfolioSummaryRead,
    PositionLotRead,
    PositionRead,
)
from app.schemas.risk import RiskCheckResultRead, RiskSnapshotRead


class TradingContextRead(BaseModel):
    portfolio_id: str | None
    account_id: str | None
    trade_date: date
    broker_type: str
    environment: str


class TradingAccountRead(BaseModel):
    id: str
    portfolio_id: str
    name: str
    account_type: str
    currency: str
    cash_balance: Decimal
    available_cash: Decimal
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TradingOverviewSummaryRead(BaseModel):
    portfolio_count: int
    account_count: int
    position_count: int
    open_order_plan_count: int
    pending_risk_count: int
    pass_order_plan_count: int
    warn_order_plan_count: int
    block_order_plan_count: int
    submitted_order_count: int
    filled_order_count: int
    trade_count: int
    risk_check_count: int
    open_data_quality_issue_count: int
    emergency_stop_active: bool
    live_trading_enabled: bool


class TradingPendingActionRead(BaseModel):
    action_type: str
    severity: str
    title: str
    description: str
    subject_type: str
    subject_id: str | None = None


class TradingTimelineItemRead(BaseModel):
    id: str
    item_type: str
    title: str
    description: str
    occurred_at: datetime
    status: str | None = None
    subject_id: str | None = None


class TradingOverviewRead(BaseModel):
    projection_version: Literal["v1"] = "v1"
    cache_key: str
    as_of: datetime
    workspace: str | None = None
    findings: list[str] = Field(default_factory=list)
    context: TradingContextRead
    summary: TradingOverviewSummaryRead
    portfolios: list[PortfolioRead]
    accounts: list[TradingAccountRead]
    portfolio_summary: PortfolioSummaryRead | None
    positions: list[PositionRead]
    position_lots: list[PositionLotRead] = Field(default_factory=list)
    corporate_action_entitlements: list[CorporateActionEntitlementRead] = Field(
        default_factory=list
    )
    order_plans: list[OrderPlanRead]
    orders: list[OrderRead]
    trades: list[TradeRead]
    risk_checks: list[RiskCheckResultRead]
    risk_snapshots: list[RiskSnapshotRead] = Field(default_factory=list)
    risk_summary: dict[str, int]
    broker_status: BrokerStatusRead
    reconciliation_runs: list[ReconciliationRunRead] = Field(default_factory=list)
    data_quality_issues: list[DataQualityIssueRead]
    pending_actions: list[TradingPendingActionRead]
    timeline: list[TradingTimelineItemRead]
