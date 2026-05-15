from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BacktestCreateRequest(BaseModel):
    strategy_code: str
    version: str = "v1"
    market: str
    symbols: list[str] = Field(min_length=1)
    start_date: date
    end_date: date
    initial_cash: Decimal
    fee_model: dict[str, object] = Field(default_factory=dict)
    slippage_model: dict[str, object] = Field(default_factory=dict)


class BacktestReportRead(BaseModel):
    id: str
    backtest_run_id: str
    metrics: dict[str, Any]
    summary: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BacktestRunRead(BaseModel):
    id: str
    strategy_version_id: str
    strategy_code: str
    strategy_version: str
    name: str
    status: str
    market: str
    universe: dict[str, Any]
    start_date: date
    end_date: date
    initial_cash: Decimal
    cash: Decimal
    holdings: dict[str, Any]
    parameters: dict[str, Any]
    fee_model: dict[str, Any]
    slippage_model: dict[str, Any]
    rule_snapshot: dict[str, Any]
    started_at: datetime
    finished_at: datetime | None
    message: str | None
    created_at: datetime
    report: BacktestReportRead | None = None


class BacktestEquityPointRead(BaseModel):
    id: str
    backtest_run_id: str
    trade_date: date
    cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    daily_return: Decimal
    drawdown: Decimal
    positions: dict[str, Any]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BacktestTradeRead(BaseModel):
    id: str
    backtest_run_id: str
    market: str
    symbol: str
    side: str
    trade_date: date
    price: Decimal
    quantity: int
    gross_amount: Decimal
    fee: Decimal
    slippage: Decimal
    net_amount: Decimal
    reason: str
    signal_id: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
