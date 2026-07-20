from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class BacktestConfig:
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    initial_cash: Decimal
    fee_model: dict[str, object] = field(default_factory=dict)
    slippage_model: dict[str, object] = field(default_factory=dict)
    execution: dict[str, object] = field(default_factory=lambda: {"price": "next_open"})
    price_adjustment_mode: Literal["raw"] = "raw"


@dataclass(frozen=True)
class OrderIntent:
    market: str
    symbol: str
    side: str
    signal_date: date
    trade_date: date
    reason: str
    signal_id: str | None = None


@dataclass(frozen=True)
class ExecutedTrade:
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
    signal_id: str | None = None


@dataclass(frozen=True)
class EquitySnapshot:
    trade_date: date
    cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    daily_return: Decimal
    drawdown: Decimal
    positions: dict[str, object]


@dataclass(frozen=True)
class BacktestResult:
    equity_points: list[EquitySnapshot]
    trades: list[ExecutedTrade]
    metrics: dict[str, object]
    summary: str
    final_cash: Decimal
    final_holdings: dict[str, object]
    skipped_orders: list[dict[str, object]]
