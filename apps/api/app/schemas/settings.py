from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import SessionRead, UserRead
from app.schemas.broker import BrokerStatusRead
from app.schemas.system import SystemStatusResponse


class SettingsSummaryRead(BaseModel):
    active_account_count: int
    broker_connection_count: int
    active_session_count: int
    system_issue_count: int
    emergency_stop_active: bool
    live_trading_enabled: bool


class SettingsAccountRead(BaseModel):
    id: str
    portfolio_id: str
    portfolio_name: str
    name: str
    account_type: str
    currency: str
    cash_balance: Decimal
    available_cash: Decimal
    created_at: datetime
    updated_at: datetime


class SettingsOverviewRead(BaseModel):
    projection_version: Literal["v1"] = "v1"
    cache_key: str
    as_of: datetime
    findings: list[str] = Field(default_factory=list)
    user: UserRead
    summary: SettingsSummaryRead
    accounts: list[SettingsAccountRead]
    broker_status: BrokerStatusRead
    sessions: list[SessionRead]
    system_status: SystemStatusResponse
