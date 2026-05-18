from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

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
    user: UserRead
    summary: SettingsSummaryRead
    accounts: list[SettingsAccountRead]
    broker_status: BrokerStatusRead
    sessions: list[SessionRead]
    system_status: SystemStatusResponse
