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


class PythonBacktestCreateRequest(BaseModel):
    name: str = "Python 策略验证"
    code: str
    market: str
    symbols: list[str] = Field(min_length=1)
    start_date: date
    end_date: date
    initial_cash: Decimal
    data_items: list[str] = Field(default_factory=lambda: ["cn_a_daily_bars"])
    parameters: dict[str, Any] = Field(default_factory=dict)


class PythonBacktestParameterScanRequest(PythonBacktestCreateRequest):
    parameter_grid: dict[str, list[Any]] = Field(min_length=1)
    sort_metric: str = "sharpe_ratio"


class PythonBacktestEquityPointRead(BaseModel):
    trade_date: date
    cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    daily_return: Decimal
    positions: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestTradeRead(BaseModel):
    trade_date: date
    market: str
    symbol: str
    side: str
    price: Decimal
    quantity: int
    gross_amount: Decimal
    commission: Decimal
    slippage_bps: Decimal
    reason: str

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestRecordRead(BaseModel):
    trade_date: date
    values: dict[str, Any]

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestDataDependencyRead(BaseModel):
    data_item_code: str
    status: str
    record_count: int
    latest_observed_at: str | None
    coverage: dict[str, Any]
    message: str

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestRunRead(BaseModel):
    id: str
    name: str
    status: str
    engine: str
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    initial_cash: Decimal
    final_cash: Decimal
    final_equity: Decimal
    parameters: dict[str, Any]
    data_items: list[str]
    data_dependencies: list[PythonBacktestDataDependencyRead]
    metrics: dict[str, Any]
    summary: str
    equity: list[PythonBacktestEquityPointRead]
    trades: list[PythonBacktestTradeRead]
    records: list[PythonBacktestRecordRead]

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestParameterScanCandidateRead(BaseModel):
    rank: int
    parameters: dict[str, Any]
    metrics: dict[str, Any]
    summary: str
    run: PythonBacktestRunRead

    model_config = ConfigDict(from_attributes=True)


class PythonBacktestParameterScanRead(BaseModel):
    id: str
    name: str
    status: str
    sort_metric: str
    candidate_count: int
    best_parameters: dict[str, Any]
    data_items: list[str]
    summary: str
    results: list[PythonBacktestParameterScanCandidateRead]

    model_config = ConfigDict(from_attributes=True)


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
