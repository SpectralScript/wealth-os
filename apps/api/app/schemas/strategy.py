from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class StrategyVersionRead(BaseModel):
    id: str
    strategy_id: str
    version: str
    parameters: dict[str, Any]
    description: str | None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class StrategyRead(BaseModel):
    id: str
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    current_version: StrategyVersionRead | None


class SignalRead(BaseModel):
    id: str
    strategy_version_id: str
    strategy_run_id: str
    strategy_code: str
    strategy_version: str
    market: str
    symbol: str
    signal_date: date
    signal_type: str
    direction: str
    confidence: Decimal
    status: str
    reason: str
    expires_at: datetime | None
    details: dict[str, Any]
    created_at: datetime


class StrategyRunRead(BaseModel):
    id: str
    strategy_version_id: str
    strategy_code: str
    strategy_version: str
    run_type: str
    status: str
    universe: dict[str, Any]
    start_date: date | None
    end_date: date | None
    started_at: datetime
    finished_at: datetime | None
    message: str | None
    created_at: datetime
