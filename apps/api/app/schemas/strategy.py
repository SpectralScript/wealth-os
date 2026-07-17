from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class StrategyVersionRead(BaseModel):
    id: str
    strategy_id: str
    version: str
    parameters: dict[str, Any]
    description: str | None
    language: str
    source_code: str | None
    runtime: str
    data_items: list[str]
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PythonStrategyCreateRequest(BaseModel):
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None = None
    version: str = Field(default="v1", min_length=1)
    source_code: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    data_items: list[str] = Field(default_factory=lambda: ["cn_a_daily_bars"], min_length=1)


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
