import ast
import hashlib
import importlib
import json
import math
import re
import statistics
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from itertools import product
from types import ModuleType
from typing import Any, Literal
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.application.data_products import query_snapshot_data
from app.backtesting.execution import apply_slippage, calculate_fee, quantize_money, to_decimal
from app.core.config import Settings, get_settings
from app.models import DailyBarRecord, DataItemRecord, DatasetSnapshot


@dataclass(frozen=True)
class PythonEquityPoint:
    trade_date: date
    cash: Decimal
    market_value: Decimal
    total_equity: Decimal
    daily_return: Decimal
    positions: dict[str, int]
    cumulative_return: Decimal = Decimal("0")
    drawdown: Decimal = Decimal("0")
    benchmark_equity: Decimal | None = None
    benchmark_cumulative_return: Decimal | None = None


@dataclass(frozen=True)
class PythonTrade:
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


@dataclass(frozen=True)
class PythonTargetWeightSignal:
    decision_date: date
    execution_date: date | None
    market: str
    symbol: str
    target_weight: Decimal
    phase: str
    reason: str


@dataclass(frozen=True)
class PythonRecord:
    trade_date: date
    values: dict[str, Any]


@dataclass(frozen=True)
class PythonPortfolioPosition:
    security: str
    symbol: str
    total_amount: int
    closeable_amount: int
    price: Decimal
    value: Decimal


@dataclass(frozen=True)
class PythonPortfolio:
    cash: Decimal
    available_cash: Decimal
    market_value: Decimal
    total_value: Decimal
    portfolio_value: Decimal
    positions: dict[str, PythonPortfolioPosition]


@dataclass(frozen=True)
class PythonCurrentData:
    security: str
    symbol: str
    day_open: Decimal
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    last_price: Decimal
    volume: int
    amount: Decimal
    money: Decimal
    paused: bool
    is_st: bool


@dataclass(frozen=True)
class PythonScheduledFunction:
    callback: Callable[["PythonBacktestContext"], None]
    time: str
    frequency: str = "daily"
    weekday: int | None = None
    monthday: int | None = None


@dataclass(frozen=True)
class PythonPendingOrder:
    kind: Literal[
        "target_percent",
        "target_quantity",
        "cash_amount",
        "target_value",
        "share_delta",
    ]
    symbol: str
    value: float | int | str | Decimal
    reason: str
    submitted_date: date


@dataclass(frozen=True)
class PythonDataDependency:
    data_item_code: str
    status: str
    record_count: int
    latest_observed_at: str | None
    coverage: dict[str, Any]
    message: str


@dataclass(frozen=True)
class PythonDailyBar:
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    amount: Decimal
    instrument_id: str | None = None


@dataclass(frozen=True)
class PythonDataItemSnapshot:
    data_item_code: str
    provider_code: str
    record_key: dict[str, object]
    values: dict[str, object]
    key_hash: str
    source_hash: str
    observed_at: datetime
    effective_at: datetime
    known_at: datetime
    ingested_at: datetime
    created_at: datetime


@dataclass(frozen=True)
class PythonResearchSnapshot:
    bars_by_symbol: dict[str, list[PythonDailyBar]]
    data_item_records: dict[str, list[PythonDataItemSnapshot]]
    data_dependencies: list[PythonDataDependency]
    instrument_ids_by_symbol: dict[str, str | None] = field(default_factory=dict)


@dataclass(frozen=True)
class PythonBacktestResult:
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
    data_dependencies: list[PythonDataDependency]
    metrics: dict[str, Any]
    summary: str
    equity: list[PythonEquityPoint]
    trades: list[PythonTrade]
    records: list[PythonRecord]
    target_weight_signals: list[PythonTargetWeightSignal] = field(default_factory=list)


@dataclass(frozen=True)
class PythonParameterScanCandidate:
    rank: int
    parameters: dict[str, Any]
    metrics: dict[str, Any]
    summary: str
    run: PythonBacktestResult


@dataclass(frozen=True)
class PythonParameterScanResult:
    id: str
    name: str
    status: str
    sort_metric: str
    candidate_count: int
    best_parameters: dict[str, Any]
    data_items: list[str]
    summary: str
    results: list[PythonParameterScanCandidate]


@dataclass
class PythonBacktestContext:
    market: str
    symbols: list[str]
    start_date: date
    end_date: date
    initial_cash: Decimal
    parameters: dict[str, Any]
    bars_by_symbol: dict[str, list[PythonDailyBar]]
    data_item_records: dict[str, list[PythonDataItemSnapshot]]
    instrument_ids_by_symbol: dict[str, str | None] = field(default_factory=dict)
    current_date: date | None = None
    current_data: dict[str, dict[str, Any]] = field(default_factory=dict)
    cash: Decimal = Decimal("0")
    positions: dict[str, int] = field(default_factory=dict)
    trades: list[PythonTrade] = field(default_factory=list)
    records: list[PythonRecord] = field(default_factory=list)
    commission_bps: Decimal = Decimal("0")
    min_commission: Decimal = Decimal("0")
    slippage_bps: Decimal = Decimal("0")
    benchmark_symbol: str | None = None
    daily_schedules: list[PythonScheduledFunction] = field(default_factory=list)
    current_phase: Literal["initialize", "before", "open", "handle", "close", "after"] = (
        "initialize"
    )
    pending_orders: list[PythonPendingOrder] = field(default_factory=list)
    target_weight_signals: list[PythonTargetWeightSignal] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cash = quantize_money(self.initial_cash)
        self.positions = {symbol: 0 for symbol in self.symbols}

    def parameter(self, name: str, default: Any = None) -> Any:
        return self.parameters.get(name, default)

    def set_commission(
        self,
        *,
        commission_bps: float | int | str | Decimal,
        min_fee: float | int | str | Decimal = 0,
    ) -> None:
        self.commission_bps = to_decimal(commission_bps)
        self.min_commission = to_decimal(min_fee)

    def set_slippage(self, *, slippage_bps: float | int | str | Decimal) -> None:
        self.slippage_bps = to_decimal(slippage_bps)

    def set_benchmark(self, symbol: str) -> None:
        benchmark_symbol = symbol.strip()
        if not benchmark_symbol:
            raise ValueError("基准代码不能为空。")
        self.benchmark_symbol = benchmark_symbol

    def run_daily(
        self,
        callback: Callable[["PythonBacktestContext"], None],
        *,
        time: str = "every_bar",
    ) -> None:
        if not callable(callback):
            raise ValueError("run_daily 需要传入可调用函数。")
        if time not in {"open", "close", "every_bar"}:
            raise ValueError("run_daily 仅支持 time='open'、'close' 或 'every_bar'。")
        self.daily_schedules.append(PythonScheduledFunction(callback=callback, time=time))

    def run_weekly(
        self,
        callback: Callable[["PythonBacktestContext"], None],
        *,
        weekday: int = 1,
        time: str = "every_bar",
    ) -> None:
        if weekday not in {1, 2, 3, 4, 5}:
            raise ValueError("run_weekly 仅支持 weekday=1..5。")
        self.add_scheduled_function(
            callback,
            time=time,
            frequency="weekly",
            weekday=weekday,
        )

    def run_monthly(
        self,
        callback: Callable[["PythonBacktestContext"], None],
        *,
        monthday: int = 1,
        time: str = "every_bar",
    ) -> None:
        if monthday == 0:
            raise ValueError("run_monthly 的 monthday 不能为 0。")
        self.add_scheduled_function(
            callback,
            time=time,
            frequency="monthly",
            monthday=monthday,
        )

    def add_scheduled_function(
        self,
        callback: Callable[["PythonBacktestContext"], None],
        *,
        time: str,
        frequency: str,
        weekday: int | None = None,
        monthday: int | None = None,
    ) -> None:
        if not callable(callback):
            raise ValueError("调度函数需要传入可调用函数。")
        if time not in {"open", "close", "every_bar"}:
            raise ValueError("调度 time 仅支持 'open'、'close' 或 'every_bar'。")
        self.daily_schedules.append(
            PythonScheduledFunction(
                callback=callback,
                time=time,
                frequency=frequency,
                weekday=weekday,
                monthday=monthday,
            )
        )

    def history(self, symbol: str, count: int, field_name: str = "close") -> list[float]:
        rows = self._history_rows(symbol, count)
        return [float(value_from_bar(row, field_name)) for row in rows]

    def attribute_history(
        self,
        symbol: str,
        count: int,
        unit: str = "1d",
        fields: str | list[str] | tuple[str, ...] = "close",
        skip_paused: bool = True,
        df: bool = True,
    ) -> Any:
        if unit != "1d":
            raise ValueError("attribute_history 当前仅支持 unit='1d'。")
        del skip_paused
        selected_fields = [fields] if isinstance(fields, str) else list(fields)
        rows = [
            {field_name: value_from_bar(row, field_name) for field_name in selected_fields}
            for row in self._history_rows(symbol, count)
        ]
        if not df:
            return [
                {field_name: serializable_value(value) for field_name, value in row.items()}
                for row in rows
            ]
        pandas = importlib.import_module("pandas")
        return pandas.DataFrame(rows, columns=selected_fields)

    def get_price(self, symbol: str, field_name: str = "close") -> float:
        if symbol not in self.current_data:
            raise ValueError(f"当前交易日缺少 {symbol} 行情。")
        value = self.current_data[symbol].get(field_name)
        if value is None:
            raise ValueError(f"行情字段不存在：{field_name}")
        return float(value)

    def get_current_data(self) -> dict[str, PythonCurrentData]:
        return {
            symbol: current_data_from_bar(symbol, values)
            for symbol, values in self.current_data.items()
        }

    def data_item(
        self,
        data_item_code: str,
        *,
        symbol: str | None = None,
        key: dict[str, object] | None = None,
        count: int = 5,
        fields: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        if data_item_code == "cn_a_daily_bars":
            return self.daily_bar_data_item(
                symbol=symbol,
                count=count,
                fields=fields,
            )
        return self.generic_data_item(
            data_item_code,
            symbol=symbol,
            key=key,
            count=count,
            fields=fields,
        )

    def llm_factor(
        self,
        symbol: str,
        field_name: str,
        *,
        data_item_code: str = "llm_announcement_factors",
        default: Any = None,
        key: dict[str, object] | None = None,
    ) -> Any:
        rows = self.generic_data_item(
            data_item_code,
            symbol=symbol,
            key=key,
            count=1,
            fields=[field_name],
        )
        if not rows:
            return default
        return rows[-1].get(field_name, default)

    def daily_bar_data_item(
        self,
        *,
        symbol: str | None,
        count: int,
        fields: list[str] | None,
    ) -> list[dict[str, Any]]:
        selected_symbol = symbol or self.symbols[0]
        rows = self._history_rows(selected_symbol, count)
        selected_fields = fields or [
            "trade_date",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "amount",
        ]
        return [
            {
                field_name: serializable_value(value_from_bar(row, field_name))
                for field_name in selected_fields
            }
            for row in rows
        ]

    def generic_data_item(
        self,
        data_item_code: str,
        *,
        symbol: str | None,
        key: dict[str, object] | None,
        count: int,
        fields: list[str] | None,
    ) -> list[dict[str, Any]]:
        if self.current_date is None:
            return []
        key_filters = dict(key or {})
        if symbol:
            key_filters["symbol"] = symbol
        records = self.data_item_records.get(data_item_code, [])
        latest_versions: dict[tuple[str, str], PythonDataItemSnapshot] = {}
        for record in records:
            if not data_item_snapshot_matches(
                record,
                current_date=self.current_date,
                market=self.market,
                key_filters=key_filters,
            ):
                continue
            identity = (record.provider_code, record.key_hash)
            current = latest_versions.get(identity)
            if current is None or data_item_version_order(record) > (
                data_item_version_order(current)
            ):
                latest_versions[identity] = record
        filtered_records = sorted(
            latest_versions.values(),
            key=data_item_version_order,
        )
        selected_records = filtered_records[-max(count, 0) :]
        rows = [data_item_snapshot_to_row(record) for record in selected_records]
        if not fields:
            return rows
        return [
            {field_name: row[field_name] for field_name in fields if field_name in row}
            for row in rows
        ]

    def order_target_percent(
        self,
        symbol: str,
        target_percent: float,
        reason: str = "python_order_target_percent",
    ) -> None:
        self.record_target_weight_signal(
            symbol,
            target_percent=target_percent,
            reason=reason,
        )
        if self.defer_order("target_percent", symbol, target_percent, reason):
            return
        self.execute_target_percent(symbol, target_percent, reason=reason)

    def execute_target_percent(
        self,
        symbol: str,
        target_percent: float,
        *,
        reason: str,
    ) -> None:
        target_value = quantize_money(self.total_equity() * Decimal(str(target_percent)))
        self.order_target_value(symbol, target_value, reason=reason)

    def record_target_weight_signal(
        self,
        symbol: str,
        *,
        target_percent: float,
        reason: str,
    ) -> None:
        if self.current_date is None:
            raise ValueError("策略尚未进入交易日。")
        if symbol not in self.symbols:
            raise ValueError(f"目标权重证券不在本次研究范围：{symbol}。")
        target_weight = Decimal(str(target_percent))
        if not target_weight.is_finite():
            raise ValueError("目标权重必须是有限数值。")
        self.target_weight_signals.append(
            PythonTargetWeightSignal(
                decision_date=self.current_date,
                execution_date=self.target_weight_execution_date(),
                market=self.market,
                symbol=symbol,
                target_weight=target_weight,
                phase=self.current_phase,
                reason=reason,
            )
        )

    def target_weight_execution_date(self) -> date | None:
        if self.current_date is None:
            return None
        if self.current_phase in {"before", "open", "handle"}:
            return self.current_date
        future_dates = [
            candidate
            for candidate in trading_dates(
                {
                    symbol: [
                        row for row in rows if self.start_date <= row.trade_date <= self.end_date
                    ]
                    for symbol, rows in self.bars_by_symbol.items()
                    if symbol in self.symbols
                }
            )
            if candidate > self.current_date
        ]
        return future_dates[0] if future_dates else None

    def order_target(
        self,
        symbol: str,
        quantity: int,
        reason: str = "python_order_target",
    ) -> None:
        if self.defer_order("target_quantity", symbol, quantity, reason):
            return
        current_quantity = self.positions.get(symbol, 0)
        self.order_shares(symbol, quantity - current_quantity, reason=reason)

    def order_value(
        self,
        symbol: str,
        cash_amount: float | int | str | Decimal,
        reason: str = "python_order_value",
    ) -> None:
        if self.defer_order("cash_amount", symbol, cash_amount, reason):
            return
        price = self.close_price(symbol)
        target_delta_value = to_decimal(cash_amount)
        if abs(target_delta_value) < price:
            return
        side = "buy" if target_delta_value > 0 else "sell"
        execution_price = self.execution_price(price, side)
        desired_quantity = int(abs(target_delta_value) / execution_price)
        quantity = max((desired_quantity // 100) * 100, 0)
        self.execute_order(
            symbol,
            side=side,
            quantity=quantity,
            price=execution_price,
            reason=reason,
        )

    def order_target_value(
        self,
        symbol: str,
        target_value: float | int | str | Decimal,
        reason: str = "python_order_target_value",
    ) -> None:
        if self.defer_order("target_value", symbol, target_value, reason):
            return
        if symbol not in self.current_data:
            raise ValueError(f"当前交易日缺少 {symbol} 行情。")
        close_price = self.close_price(symbol)
        current_quantity = self.positions.get(symbol, 0)
        current_value = quantize_money(close_price * current_quantity)
        delta_value = quantize_money(to_decimal(target_value) - current_value)
        if abs(delta_value) < close_price:
            return

        side = "buy" if delta_value > 0 else "sell"
        price = self.execution_price(close_price, side)
        desired_quantity = int(abs(delta_value) / price)
        quantity = max((desired_quantity // 100) * 100, 0)
        self.execute_order(symbol, side=side, quantity=quantity, price=price, reason=reason)

    def order_shares(
        self,
        symbol: str,
        quantity: int,
        reason: str = "python_order_shares",
    ) -> None:
        if self.defer_order("share_delta", symbol, quantity, reason):
            return
        if quantity == 0:
            return
        close_price = self.close_price(symbol)
        side = "buy" if quantity > 0 else "sell"
        execution_price = self.execution_price(close_price, side)
        self.execute_order(
            symbol,
            side=side,
            quantity=abs(quantity),
            price=execution_price,
            reason=reason,
        )

    def defer_order(
        self,
        kind: Literal[
            "target_percent",
            "target_quantity",
            "cash_amount",
            "target_value",
            "share_delta",
        ],
        symbol: str,
        value: float | int | str | Decimal,
        reason: str,
    ) -> bool:
        if self.current_phase == "initialize":
            raise ValueError("initialize 阶段不能下单，请在盘前或交易时段提交。")
        if self.current_phase not in {"before", "close", "after"}:
            return False
        if self.current_date is None:
            raise ValueError("策略尚未进入交易日。")
        self.pending_orders.append(
            PythonPendingOrder(
                kind=kind,
                symbol=symbol,
                value=value,
                reason=reason,
                submitted_date=self.current_date,
            )
        )
        return True

    def execute_pending_orders(self) -> None:
        pending_orders = self.pending_orders
        self.pending_orders = []
        for order in pending_orders:
            if order.kind == "target_percent":
                self.execute_target_percent(
                    order.symbol,
                    float(order.value),
                    reason=order.reason,
                )
            elif order.kind == "target_quantity":
                self.order_target(order.symbol, int(order.value), reason=order.reason)
            elif order.kind == "cash_amount":
                self.order_value(order.symbol, order.value, reason=order.reason)
            elif order.kind == "target_value":
                self.order_target_value(order.symbol, order.value, reason=order.reason)
            else:
                self.order_shares(order.symbol, int(order.value), reason=order.reason)

    def close_price(self, symbol: str) -> Decimal:
        if symbol not in self.current_data:
            raise ValueError(f"当前交易日缺少 {symbol} 行情。")
        return Decimal(str(self.current_data[symbol]["close"]))

    def execution_price(self, close_price: Decimal, side: str) -> Decimal:
        return apply_slippage(
            close_price,
            side,
            {"slippage_bps": self.slippage_bps},
        )

    def execute_order(
        self,
        symbol: str,
        *,
        side: str,
        quantity: int,
        price: Decimal,
        reason: str,
    ) -> None:
        current_quantity = self.positions.get(symbol, 0)
        if quantity <= 0:
            return

        if side == "buy":
            quantity = min(quantity, self.affordable_lot_quantity(price))
            if quantity <= 0:
                return
            gross_amount = quantize_money(price * quantity)
            commission = self.calculate_commission(gross_amount)
            self.cash = quantize_money(self.cash - gross_amount - commission)
            self.positions[symbol] = current_quantity + quantity
        else:
            quantity = min(quantity, current_quantity)
            if quantity <= 0:
                return
            gross_amount = quantize_money(price * quantity)
            commission = self.calculate_commission(gross_amount)
            self.cash = quantize_money(self.cash + gross_amount - commission)
            self.positions[symbol] = current_quantity - quantity

        if self.current_date is None:
            raise ValueError("策略尚未进入交易日。")
        self.trades.append(
            PythonTrade(
                trade_date=self.current_date,
                market=self.market,
                symbol=symbol,
                side=side,
                price=price,
                quantity=quantity,
                gross_amount=gross_amount,
                commission=commission,
                slippage_bps=self.slippage_bps,
                reason=reason,
            )
        )

    def affordable_lot_quantity(self, price: Decimal) -> int:
        quantity = max((int(self.cash / price) // 100) * 100, 0)
        while quantity >= 100:
            gross_amount = quantize_money(price * quantity)
            commission = self.calculate_commission(gross_amount)
            if gross_amount + commission <= self.cash:
                return quantity
            quantity -= 100
        return 0

    def calculate_commission(self, gross_amount: Decimal) -> Decimal:
        return calculate_fee(
            gross_amount,
            {"commission_bps": self.commission_bps, "min_fee": self.min_commission},
        )

    def record(self, **values: Any) -> None:
        if self.current_date is None:
            return
        self.records.append(
            PythonRecord(
                trade_date=self.current_date,
                values={key: serializable_value(value) for key, value in values.items()},
            )
        )

    def record_factor(
        self,
        symbol: str,
        factor_code: str,
        exposure: float | int | str | Decimal,
        *,
        name: str,
        formula: str,
        observation_count: int,
        normalization: str = "zscore",
    ) -> None:
        if self.current_date is None:
            return
        normalized_symbol = symbol.strip()
        if normalized_symbol not in self.symbols:
            raise ValueError(f"因子证券不在本次研究范围：{normalized_symbol}。")
        instrument_id = self.instrument_ids_by_symbol.get(normalized_symbol)
        if instrument_id is None:
            raise ValueError(
                f"因子证券 {normalized_symbol} 缺少永久 instrument_id，不能发布正式载荷。"
            )
        normalized_code = factor_code.strip().lower()
        if re.fullmatch(r"[a-z][a-z0-9_]{1,63}", normalized_code) is None:
            raise ValueError("因子代码必须使用 2-64 位小写字母、数字或下划线。")
        normalized_name = name.strip()
        normalized_formula = formula.strip()
        if not normalized_name or len(normalized_name) > 160:
            raise ValueError("因子名称不能为空且不能超过 160 个字符。")
        if not normalized_formula or len(normalized_formula) > 2000:
            raise ValueError("因子公式不能为空且不能超过 2000 个字符。")
        if normalization != "zscore":
            raise ValueError("正式横截面因子当前只接受 normalization='zscore'。")
        if observation_count < 1:
            raise ValueError("因子观测数必须大于 0。")
        normalized_exposure = float(exposure)
        if not math.isfinite(normalized_exposure):
            raise ValueError("因子载荷必须是有限数值。")
        self.record(
            record_type="factor_exposure",
            contract="wealthquant.factor-exposure-record.v1",
            instrument_id=instrument_id,
            market=self.market,
            symbol=normalized_symbol,
            factor_code=normalized_code,
            factor_name=normalized_name,
            factor_formula=normalized_formula,
            exposure=normalized_exposure,
            observation_count=observation_count,
            normalization=normalization,
        )

    @property
    def portfolio(self) -> PythonPortfolio:
        market_value = self.market_value()
        total_value = quantize_money(self.cash + market_value)
        return PythonPortfolio(
            cash=self.cash,
            available_cash=self.cash,
            market_value=market_value,
            total_value=total_value,
            portfolio_value=total_value,
            positions=self.portfolio_positions(),
        )

    def portfolio_positions(self) -> dict[str, PythonPortfolioPosition]:
        positions: dict[str, PythonPortfolioPosition] = {}
        for symbol, quantity in self.positions.items():
            if quantity == 0:
                continue
            price_value = self.current_data.get(symbol, {}).get("close")
            if price_value is None:
                continue
            price = Decimal(str(price_value))
            positions[symbol] = PythonPortfolioPosition(
                security=symbol,
                symbol=symbol,
                total_amount=quantity,
                closeable_amount=quantity,
                price=price,
                value=quantize_money(price * quantity),
            )
        return positions

    def run_scheduled(self, time: str) -> None:
        for scheduled_function in self.daily_schedules:
            if scheduled_function.time == time and self.schedule_matches(scheduled_function):
                scheduled_function.callback(self)

    def schedule_matches(self, scheduled_function: PythonScheduledFunction) -> bool:
        if self.current_date is None:
            return False
        if scheduled_function.frequency == "daily":
            return True
        if scheduled_function.frequency == "weekly":
            return self.current_date.isoweekday() == scheduled_function.weekday
        if scheduled_function.frequency == "monthly":
            monthday = scheduled_function.monthday or 1
            trading_dates_in_month = [
                row.trade_date
                for rows in self.bars_by_symbol.values()
                for row in rows
                if row.trade_date.year == self.current_date.year
                and row.trade_date.month == self.current_date.month
            ]
            ranked_dates = sorted(set(trading_dates_in_month))
            if monthday > 0:
                index = monthday - 1
            else:
                index = len(ranked_dates) + monthday
            return 0 <= index < len(ranked_dates) and self.current_date == ranked_dates[index]
        return False

    def total_equity(self) -> Decimal:
        return quantize_money(self.cash + self.market_value())

    def market_value(self) -> Decimal:
        total = Decimal("0")
        for symbol, quantity in self.positions.items():
            price_value = self.current_data.get(symbol, {}).get("close")
            if price_value is not None:
                total += Decimal(str(price_value)) * quantity
        return quantize_money(total)

    def _history_rows(self, symbol: str, count: int) -> list[PythonDailyBar]:
        if self.current_date is None:
            return []
        include_current_session = self.current_phase in {"close", "after"}
        rows = [
            row
            for row in self.bars_by_symbol.get(symbol, [])
            if row.trade_date < self.current_date
            or (include_current_session and row.trade_date == self.current_date)
        ]
        return rows[-max(count, 0) :]


def run_python_backtest(
    db: Session,
    *,
    name: str,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    data_items: list[str],
    parameters: dict[str, Any] | None = None,
) -> PythonBacktestResult:
    snapshot = prepare_python_research_snapshot(
        db,
        code=code,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        data_items=data_items,
    )
    return run_python_backtest_from_snapshot(
        name=name,
        code=code,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        data_items=data_items,
        parameters=parameters,
        snapshot=snapshot,
    )


def run_python_backtest_from_snapshot(
    *,
    name: str,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    data_items: list[str],
    snapshot: PythonResearchSnapshot,
    parameters: dict[str, Any] | None = None,
    cost_multiplier: Decimal = Decimal("1"),
) -> PythonBacktestResult:
    if cost_multiplier < Decimal("1"):
        raise ValueError("成本压力倍数不能小于 1。")
    universe_bars_by_symbol = {
        symbol: [
            row
            for row in snapshot.bars_by_symbol.get(symbol, [])
            if start_date <= row.trade_date <= end_date
        ]
        for symbol in symbols
    }
    context = PythonBacktestContext(
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        parameters=dict(parameters or {}),
        bars_by_symbol={symbol: list(rows) for symbol, rows in snapshot.bars_by_symbol.items()},
        data_item_records=snapshot.data_item_records,
        instrument_ids_by_symbol=dict(snapshot.instrument_ids_by_symbol),
    )
    namespace = execute_strategy_code(code, context)
    initialize = callable_from_namespace(namespace, "initialize")
    if initialize is not None:
        initialize(context)
    context.commission_bps *= cost_multiplier
    context.min_commission *= cost_multiplier
    context.slippage_bps *= cost_multiplier
    handle_data = callable_from_namespace(namespace, "handle_data")
    before_trading_start = callable_from_namespace(namespace, "before_trading_start")
    after_trading_end = callable_from_namespace(namespace, "after_trading_end")
    if handle_data is None and not context.daily_schedules:
        raise ValueError("Python 策略必须定义 handle_data(context, data) 或 run_daily 调度。")
    if (
        context.benchmark_symbol is not None
        and context.benchmark_symbol not in context.bars_by_symbol
    ):
        raise ValueError(
            "沙箱无法在运行期访问数据库。请使用字面量调用 "
            "set_benchmark('000300.SH')，以便任务入队前预加载基准行情。"
        )

    equity_points: list[PythonEquityPoint] = []
    previous_equity = quantize_money(initial_cash)
    for trade_date in trading_dates(universe_bars_by_symbol):
        context.current_date = trade_date
        context.current_phase = "before"
        context.current_data = build_previous_close_data(
            context.bars_by_symbol,
            trade_date,
        )
        if before_trading_start is not None:
            before_trading_start(context)

        context.current_phase = "open"
        context.current_data = build_open_data(context.bars_by_symbol, trade_date)
        context.execute_pending_orders()
        context.run_scheduled("open")

        context.current_phase = "handle"
        context.run_scheduled("every_bar")
        if handle_data is not None:
            handle_data(context, context.current_data)

        context.current_phase = "close"
        context.current_data = build_current_data(context.bars_by_symbol, trade_date)
        context.run_scheduled("close")

        context.current_phase = "after"
        if after_trading_end is not None:
            after_trading_end(context)
        total_equity = context.total_equity()
        daily_return = (
            Decimal("0")
            if previous_equity == Decimal("0")
            else quantize_money((total_equity - previous_equity) / previous_equity)
        )
        equity_points.append(
            PythonEquityPoint(
                trade_date=trade_date,
                cash=context.cash,
                market_value=context.market_value(),
                total_equity=total_equity,
                daily_return=daily_return,
                positions=dict(context.positions),
            )
        )
        previous_equity = total_equity

    equity_points = enrich_equity_points(
        equity_points,
        initial_cash=initial_cash,
        benchmark_bars=(
            context.bars_by_symbol.get(context.benchmark_symbol, [])
            if context.benchmark_symbol is not None
            else []
        ),
    )
    final_equity = equity_points[-1].total_equity if equity_points else context.cash
    metrics = build_python_metrics(
        initial_cash=initial_cash,
        final_equity=final_equity,
        equity_points=equity_points,
        trades=context.trades,
        benchmark_symbol=context.benchmark_symbol,
        benchmark_bars=(
            context.bars_by_symbol.get(context.benchmark_symbol, [])
            if context.benchmark_symbol is not None
            else []
        ),
    )
    metrics.update(
        {
            "commission_bps": str(context.commission_bps),
            "minimum_commission": str(context.min_commission),
            "slippage_bps": str(context.slippage_bps),
            "cost_multiplier": str(cost_multiplier),
        }
    )
    return PythonBacktestResult(
        id=str(uuid4()),
        name=name,
        status="completed",
        engine="python_research_v1",
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        final_cash=context.cash,
        final_equity=final_equity,
        parameters=dict(context.parameters),
        data_items=data_items,
        data_dependencies=snapshot.data_dependencies,
        metrics=metrics,
        summary=f"Python 回测完成，交易 {len(context.trades)} 笔，最终权益 {final_equity}。",
        equity=equity_points,
        trades=context.trades,
        records=context.records,
        target_weight_signals=context.target_weight_signals,
    )


def prepare_python_research_snapshot(
    db: Session,
    *,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    data_items: list[str],
    dataset_snapshot_id: str | None = None,
    dataset_reference: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> PythonResearchSnapshot:
    benchmark_symbols = extract_literal_benchmark_symbols(code)
    load_symbols = list(dict.fromkeys([*symbols, *benchmark_symbols]))
    legacy_bars_by_symbol = load_daily_bars(
        db,
        market=market,
        symbols=load_symbols,
        start_date=start_date,
        end_date=end_date,
    )
    reference_evidence = dict(dataset_reference or {})
    if dataset_snapshot_id is not None:
        bars_by_symbol, snapshot_query_evidence = load_daily_bars_from_dataset_snapshot(
            db,
            snapshot_id=dataset_snapshot_id,
            market=market,
            symbols=load_symbols,
            start_date=start_date,
            end_date=end_date,
            settings=settings or get_settings(),
        )
        snapshot_hash = research_daily_bars_hash(bars_by_symbol)
        legacy_hash = research_daily_bars_hash(legacy_bars_by_symbol)
        if snapshot_hash != legacy_hash:
            raise ValueError(
                "数据 Snapshot 与兼容热投影双读不一致，研究任务已停止；"
                "请重建热投影或重新发布 Snapshot 后重试。"
            )
        reference_evidence.update(snapshot_query_evidence)
        reference_evidence.update(
            {
                "read_mode": "dataset_snapshot",
                "dual_read_status": "matched",
                "snapshot_rows_sha256": snapshot_hash,
                "legacy_rows_sha256": legacy_hash,
            }
        )
    else:
        bars_by_symbol = legacy_bars_by_symbol
        reference_evidence.update(
            {
                "read_mode": "legacy_hot_projection",
                "dual_read_status": "not_applicable",
                "legacy_rows_sha256": research_daily_bars_hash(legacy_bars_by_symbol),
            }
        )
    instrument_ids_by_symbol = resolve_snapshot_instrument_ids(
        db,
        market=market,
        symbols=load_symbols,
        start_date=start_date,
        end_date=end_date,
        bars_by_symbol=bars_by_symbol,
    )
    bars_by_symbol = attach_research_instrument_ids(
        bars_by_symbol,
        instrument_ids_by_symbol=instrument_ids_by_symbol,
    )
    data_item_records = load_data_item_snapshots(db, data_items=data_items)
    data_dependencies = build_data_dependencies_from_snapshot(
        market=market,
        symbols=symbols,
        data_items=data_items,
        bars_by_symbol=bars_by_symbol,
        data_item_records=data_item_records,
        as_of_date=end_date,
        daily_bar_reference=reference_evidence,
    )
    return PythonResearchSnapshot(
        bars_by_symbol=bars_by_symbol,
        data_item_records=data_item_records,
        data_dependencies=data_dependencies,
        instrument_ids_by_symbol=instrument_ids_by_symbol,
    )


def build_data_dependencies(
    db: Session,
    *,
    market: str,
    symbols: list[str],
    data_items: list[str],
    bars_by_symbol: dict[str, list[DailyBarRecord]],
) -> list[PythonDataDependency]:
    snapshots = load_data_item_snapshots(db, data_items=data_items)
    return build_data_dependencies_from_snapshot(
        market=market,
        symbols=symbols,
        data_items=data_items,
        bars_by_symbol={
            symbol: [daily_bar_to_snapshot(row) for row in rows]
            for symbol, rows in bars_by_symbol.items()
        },
        data_item_records=snapshots,
        as_of_date=max(
            (row.trade_date for rows in bars_by_symbol.values() for row in rows),
            default=None,
        ),
    )


def build_data_dependencies_from_snapshot(
    *,
    market: str,
    symbols: list[str],
    data_items: list[str],
    bars_by_symbol: dict[str, list[PythonDailyBar]],
    data_item_records: dict[str, list[PythonDataItemSnapshot]],
    as_of_date: date | None = None,
    daily_bar_reference: dict[str, Any] | None = None,
) -> list[PythonDataDependency]:
    dependencies: list[PythonDataDependency] = []
    for data_item in data_items:
        if data_item == "cn_a_daily_bars":
            dependencies.append(
                build_daily_bar_dependency(
                    symbols=symbols,
                    bars_by_symbol=bars_by_symbol,
                    reference=daily_bar_reference,
                )
            )
        elif data_item not in data_item_records:
            dependencies.append(
                missing_generic_data_dependency(
                    data_item_code=data_item,
                    symbols=symbols,
                    message=(
                        "数据项记录表尚未初始化。请先运行数据库迁移并同步或导入 "
                        f"{data_item}，再运行依赖该数据项的 Python 策略。"
                    ),
                )
            )
        else:
            dependencies.append(
                build_generic_data_dependency_from_snapshot(
                    market=market,
                    symbols=symbols,
                    data_item_code=data_item,
                    records=data_item_records[data_item],
                    as_of_date=as_of_date,
                )
            )
    return dependencies


def build_daily_bar_dependency(
    *,
    symbols: list[str],
    bars_by_symbol: dict[str, list[PythonDailyBar]],
    reference: dict[str, Any] | None = None,
) -> PythonDataDependency:
    by_symbol = {symbol: len(bars_by_symbol.get(symbol, [])) for symbol in symbols}
    missing_symbols = [symbol for symbol, count in by_symbol.items() if count == 0]
    all_rows = [row for rows in bars_by_symbol.values() for row in rows]
    latest_trade_date = max((row.trade_date for row in all_rows), default=None)
    record_count = sum(by_symbol.values())
    status = "missing" if missing_symbols else "ready"
    read_mode = str((reference or {}).get("read_mode", "legacy_hot_projection"))
    message = (
        (
            "A 股日 K 已从不可变 Snapshot 读取，并通过兼容热投影双读一致性检查。"
            if read_mode == "dataset_snapshot"
            else "A 股日 K 数据覆盖当前回测标的；当前仍使用兼容热投影。"
        )
        if status == "ready"
        else "请先同步并发布 cn_a_daily_bars research Snapshot，再运行 Python 回测。"
    )
    coverage: dict[str, Any] = {
        "by_symbol": by_symbol,
        "missing_symbols": missing_symbols,
    }
    if reference:
        coverage["dataset_reference"] = reference
    return PythonDataDependency(
        data_item_code="cn_a_daily_bars",
        status=status,
        record_count=record_count,
        latest_observed_at=latest_trade_date.isoformat() if latest_trade_date else None,
        coverage=coverage,
        message=message,
    )


def build_generic_data_dependency(
    db: Session,
    *,
    market: str,
    symbols: list[str],
    data_item_code: str,
) -> PythonDataDependency:
    snapshots = load_data_item_snapshots(db, data_items=[data_item_code])
    if data_item_code not in snapshots:
        return missing_generic_data_dependency(
            data_item_code=data_item_code,
            symbols=symbols,
            message=(
                "数据项记录表尚未初始化。请先运行数据库迁移并同步或导入 "
                f"{data_item_code}，再运行依赖该数据项的 Python 策略。"
            ),
        )
    return build_generic_data_dependency_from_snapshot(
        market=market,
        symbols=symbols,
        data_item_code=data_item_code,
        records=snapshots[data_item_code],
    )


def build_generic_data_dependency_from_snapshot(
    *,
    market: str,
    symbols: list[str],
    data_item_code: str,
    records: list[PythonDataItemSnapshot],
    as_of_date: date | None = None,
) -> PythonDataDependency:
    matching_records = latest_data_item_versions(
        [
            record
            for record in records
            if generic_dependency_snapshot_matches(record, market=market)
            and (
                as_of_date is None
                or normalize_snapshot_datetime(record.known_at).date() <= as_of_date
            )
        ]
    )
    by_symbol = {
        symbol: sum(
            1
            for record in matching_records
            if str(data_item_snapshot_to_row(record).get("symbol", "")) == symbol
        )
        for symbol in symbols
    }
    missing_symbols = [symbol for symbol, count in by_symbol.items() if count == 0]
    latest_observed_at = max(
        (record.known_at for record in matching_records),
        default=None,
    )
    status = "missing" if missing_symbols else "ready"
    if status == "missing":
        return missing_generic_data_dependency(
            data_item_code=data_item_code,
            symbols=symbols,
            by_symbol=by_symbol,
            message=f"请先同步或导入 {data_item_code}，再运行依赖该数据项的 Python 策略。",
        )
    return PythonDataDependency(
        data_item_code=data_item_code,
        status="ready",
        record_count=len(matching_records),
        latest_observed_at=latest_observed_at.isoformat() if latest_observed_at else None,
        coverage={
            "by_symbol": by_symbol,
            "missing_symbols": missing_symbols,
            "temporal_semantics": "known_at_lte_backtest_end",
        },
        message=f"{data_item_code} 已覆盖当前回测标的。",
    )


def missing_generic_data_dependency(
    *,
    data_item_code: str,
    symbols: list[str],
    message: str,
    by_symbol: dict[str, int] | None = None,
) -> PythonDataDependency:
    coverage_by_symbol = by_symbol or {symbol: 0 for symbol in symbols}
    return PythonDataDependency(
        data_item_code=data_item_code,
        status="missing",
        record_count=sum(coverage_by_symbol.values()),
        latest_observed_at=None,
        coverage={
            "by_symbol": coverage_by_symbol,
            "missing_symbols": [
                symbol for symbol, count in coverage_by_symbol.items() if count == 0
            ],
        },
        message=message,
    )


def generic_dependency_snapshot_matches(
    record: PythonDataItemSnapshot,
    *,
    market: str,
) -> bool:
    record_market = record.record_key.get("market") or record.values.get("market")
    return record_market is None or str(record_market) == market


def latest_data_item_versions(
    records: list[PythonDataItemSnapshot],
) -> list[PythonDataItemSnapshot]:
    latest_versions: dict[tuple[str, str], PythonDataItemSnapshot] = {}
    for record in records:
        identity = (record.provider_code, record.key_hash)
        current = latest_versions.get(identity)
        if current is None or data_item_version_order(record) > (data_item_version_order(current)):
            latest_versions[identity] = record
    return sorted(latest_versions.values(), key=data_item_version_order)


def run_python_parameter_scan(
    db: Session,
    *,
    name: str,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    data_items: list[str],
    parameters: dict[str, Any],
    parameter_grid: dict[str, list[Any]],
    sort_metric: str,
) -> PythonParameterScanResult:
    snapshot = prepare_python_research_snapshot(
        db,
        code=code,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        data_items=data_items,
    )
    return run_python_parameter_scan_from_snapshot(
        name=name,
        code=code,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        data_items=data_items,
        parameters=parameters,
        parameter_grid=parameter_grid,
        sort_metric=sort_metric,
        snapshot=snapshot,
    )


def run_python_parameter_scan_from_snapshot(
    *,
    name: str,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    data_items: list[str],
    parameters: dict[str, Any],
    parameter_grid: dict[str, list[Any]],
    sort_metric: str,
    snapshot: PythonResearchSnapshot,
) -> PythonParameterScanResult:
    candidates: list[tuple[dict[str, Any], PythonBacktestResult]] = []
    for candidate_parameters in expand_parameter_grid(parameters, parameter_grid):
        result = run_python_backtest_from_snapshot(
            name=name,
            code=code,
            market=market,
            symbols=symbols,
            start_date=start_date,
            end_date=end_date,
            initial_cash=initial_cash,
            data_items=data_items,
            parameters=candidate_parameters,
            snapshot=snapshot,
        )
        candidates.append((candidate_parameters, result))

    sorted_candidates = sorted(
        candidates,
        key=lambda candidate: metric_sort_value(candidate[1].metrics, sort_metric),
        reverse=True,
    )
    ranked_results = [
        PythonParameterScanCandidate(
            rank=index,
            parameters=parameters,
            metrics=result.metrics,
            summary=result.summary,
            run=result,
        )
        for index, (parameters, result) in enumerate(sorted_candidates, start=1)
    ]
    best_parameters = ranked_results[0].parameters if ranked_results else dict(parameters)
    return PythonParameterScanResult(
        id=str(uuid4()),
        name=name,
        status="completed",
        sort_metric=sort_metric,
        candidate_count=len(ranked_results),
        best_parameters=best_parameters,
        data_items=data_items,
        summary=f"参数扫描完成，共验证 {len(ranked_results)} 组参数。",
        results=ranked_results,
    )


def expand_parameter_grid(
    base_parameters: dict[str, Any],
    parameter_grid: dict[str, list[Any]],
) -> list[dict[str, Any]]:
    if not parameter_grid:
        return [dict(base_parameters)]
    keys = list(parameter_grid)
    value_sets = [parameter_grid[key] for key in keys]
    if any(not values for values in value_sets):
        raise ValueError("参数扫描网格中的每个参数都至少需要一个候选值。")
    return [
        {**base_parameters, **dict(zip(keys, values, strict=True))}
        for values in product(*value_sets)
    ]


def metric_sort_value(metrics: dict[str, Any], sort_metric: str) -> Decimal:
    value = metrics.get(sort_metric, 0)
    try:
        return Decimal(str(value))
    except Exception:
        return Decimal("0")


def load_daily_bars(
    db: Session,
    *,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
) -> dict[str, list[PythonDailyBar]]:
    from app.services.market import get_instrument_by_market_symbol

    market_aliases = daily_bar_market_aliases(market)
    symbol_aliases = {symbol: daily_bar_symbol_aliases(symbol) for symbol in symbols}
    query_symbols = sorted({alias for aliases in symbol_aliases.values() for alias in aliases})
    instruments_by_symbol = {
        symbol: (
            get_instrument_by_market_symbol(
                db,
                market_code=market,
                symbol=symbol,
                as_of=start_date,
            )
            or get_instrument_by_market_symbol(
                db,
                market_code=market,
                symbol=symbol,
                as_of=end_date,
            )
        )
        for symbol in symbols
    }
    instrument_ids = {
        instrument.id for instrument in instruments_by_symbol.values() if instrument is not None
    }
    identity_filter: ColumnElement[bool] = DailyBarRecord.symbol.in_(query_symbols)
    if instrument_ids:
        identity_filter = or_(
            identity_filter,
            DailyBarRecord.instrument_id.in_(instrument_ids),
        )
    rows = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.market.in_(market_aliases),
                identity_filter,
                DailyBarRecord.trade_date >= start_date,
                DailyBarRecord.trade_date <= end_date,
            )
            .order_by(DailyBarRecord.symbol, DailyBarRecord.trade_date)
        )
    )
    result: dict[str, list[PythonDailyBar]] = {symbol: [] for symbol in symbols}
    rows_by_symbol: dict[str, list[DailyBarRecord]] = {}
    for row in rows:
        rows_by_symbol.setdefault(row.symbol, []).append(row)
    for symbol, aliases in symbol_aliases.items():
        instrument = instruments_by_symbol[symbol]
        selected_rows: dict[str, DailyBarRecord] = {}
        for alias in aliases:
            for row in rows_by_symbol.get(alias, []):
                selected_rows[row.id] = row
        if instrument is not None:
            for row in rows:
                if row.instrument_id == instrument.id:
                    selected_rows[row.id] = row
        result[symbol] = [
            daily_bar_to_snapshot(row)
            for row in sorted(
                selected_rows.values(),
                key=lambda item: (item.trade_date, item.symbol),
            )
        ]
    return result


def load_daily_bars_from_dataset_snapshot(
    db: Session,
    *,
    snapshot_id: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    settings: Settings,
) -> tuple[dict[str, list[PythonDailyBar]], dict[str, Any]]:
    snapshot = db.get(DatasetSnapshot, snapshot_id)
    if snapshot is None:
        raise ValueError("研究任务绑定的数据 Snapshot 不存在。")
    if snapshot.product_code != "cn_a_daily_bars":
        raise ValueError("研究日线只能从 cn_a_daily_bars Snapshot 读取。")

    symbol_aliases = {symbol: daily_bar_symbol_aliases(symbol) for symbol in symbols}
    query_symbols = sorted({alias for aliases in symbol_aliases.values() for alias in aliases})
    result = query_snapshot_data(
        db,
        snapshot_id=snapshot.id,
        settings=settings,
        symbols=query_symbols,
        start=start_date,
        end=end_date,
        limit=max(snapshot.row_count, 1),
    )
    market_aliases = set(daily_bar_market_aliases(market))
    rows = [
        row
        for row in result.rows
        if str(row.get("market", "")) in market_aliases
    ]
    bars_by_symbol: dict[str, list[PythonDailyBar]] = {}
    for symbol, aliases in symbol_aliases.items():
        alias_set = set(aliases)
        selected_rows = [
            row
            for row in rows
            if str(row.get("symbol", "")) in alias_set
        ]
        bars_by_symbol[symbol] = [
            PythonDailyBar(
                trade_date=_snapshot_trade_date(row["trade_date"]),
                open=Decimal(str(row["open"])),
                high=Decimal(str(row["high"])),
                low=Decimal(str(row["low"])),
                close=Decimal(str(row["close"])),
                volume=int(row["volume"]),
                amount=Decimal(str(row["amount"])),
            )
            for row in selected_rows
        ]
    return bars_by_symbol, {
        "snapshot_id": snapshot.id,
        "snapshot_manifest_sha256": snapshot.manifest_sha256,
        "query_engine": result.query_engine,
        "query_total_rows": result.total_rows,
        "loaded_symbols": symbols,
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
    }


def research_daily_bars_hash(
    bars_by_symbol: dict[str, list[PythonDailyBar]],
) -> str:
    rows = [
        {
            "symbol": symbol,
            "trade_date": row.trade_date.isoformat(),
            "open": str(row.open),
            "high": str(row.high),
            "low": str(row.low),
            "close": str(row.close),
            "volume": row.volume,
            "amount": str(row.amount),
        }
        for symbol, bars in sorted(bars_by_symbol.items())
        for row in bars
    ]
    encoded = json.dumps(
        rows,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def attach_research_instrument_ids(
    bars_by_symbol: dict[str, list[PythonDailyBar]],
    *,
    instrument_ids_by_symbol: dict[str, str | None],
) -> dict[str, list[PythonDailyBar]]:
    return {
        symbol: [
            PythonDailyBar(
                trade_date=row.trade_date,
                open=row.open,
                high=row.high,
                low=row.low,
                close=row.close,
                volume=row.volume,
                amount=row.amount,
                instrument_id=row.instrument_id or instrument_ids_by_symbol.get(symbol),
            )
            for row in rows
        ]
        for symbol, rows in bars_by_symbol.items()
    }


def _snapshot_trade_date(value: object) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def daily_bar_to_snapshot(row: DailyBarRecord) -> PythonDailyBar:
    return PythonDailyBar(
        instrument_id=row.instrument_id,
        trade_date=row.trade_date,
        open=row.open,
        high=row.high,
        low=row.low,
        close=row.close,
        volume=row.volume,
        amount=row.amount,
    )


def resolve_snapshot_instrument_ids(
    db: Session,
    *,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    bars_by_symbol: dict[str, list[PythonDailyBar]],
) -> dict[str, str | None]:
    from app.services.market import get_instrument_by_market_symbol

    resolved: dict[str, str | None] = {}
    for symbol in symbols:
        bar_instrument_ids = {
            row.instrument_id
            for row in bars_by_symbol.get(symbol, [])
            if row.instrument_id is not None
        }
        if len(bar_instrument_ids) > 1:
            raise ValueError(
                f"研究标的 {symbol} 在回测区间关联到多个 instrument_id，请先修复证券身份数据。"
            )
        if bar_instrument_ids:
            resolved[symbol] = next(iter(bar_instrument_ids))
            continue
        instrument = get_instrument_by_market_symbol(
            db,
            market_code=market,
            symbol=symbol,
            as_of=start_date,
        ) or get_instrument_by_market_symbol(
            db,
            market_code=market,
            symbol=symbol,
            as_of=end_date,
        )
        resolved[symbol] = instrument.id if instrument is not None else None
    return resolved


def load_data_item_snapshots(
    db: Session,
    *,
    data_items: list[str],
) -> dict[str, list[PythonDataItemSnapshot]]:
    requested_items = sorted(set(data_items) - {"cn_a_daily_bars"})
    if not requested_items:
        return {}
    try:
        records = list(
            db.scalars(
                select(DataItemRecord)
                .where(DataItemRecord.data_item_code.in_(requested_items))
                .order_by(
                    DataItemRecord.data_item_code,
                    DataItemRecord.effective_at,
                    DataItemRecord.known_at,
                    DataItemRecord.ingested_at,
                )
            )
        )
    except OperationalError:
        db.rollback()
        return {}
    snapshots: dict[str, list[PythonDataItemSnapshot]] = {
        data_item_code: [] for data_item_code in requested_items
    }
    for record in records:
        snapshots[record.data_item_code].append(data_item_record_to_snapshot(record))
    return snapshots


def data_item_record_to_snapshot(record: DataItemRecord) -> PythonDataItemSnapshot:
    return PythonDataItemSnapshot(
        data_item_code=record.data_item_code,
        provider_code=record.provider_code,
        record_key=dict(record.record_key),
        values=dict(record.values),
        key_hash=record.key_hash,
        source_hash=record.source_hash,
        observed_at=record.observed_at,
        effective_at=record.effective_at,
        known_at=record.known_at,
        ingested_at=record.ingested_at,
        created_at=record.created_at,
    )


def extract_literal_benchmark_symbols(code: str) -> list[str]:
    tree = ast.parse(code, filename="<wealthquant-python-strategy>", mode="exec")
    symbols: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        function_name = (
            node.func.id
            if isinstance(node.func, ast.Name)
            else node.func.attr
            if isinstance(node.func, ast.Attribute)
            else None
        )
        argument = node.args[0]
        if (
            function_name == "set_benchmark"
            and isinstance(argument, ast.Constant)
            and isinstance(argument.value, str)
            and argument.value.strip()
        ):
            symbols.append(argument.value.strip())
    return list(dict.fromkeys(symbols))


def daily_bar_market_aliases(market: str) -> list[str]:
    normalized_market = market.strip()
    if normalized_market == "CN":
        return ["CN", "CN_A"]
    if normalized_market == "CN_A":
        return ["CN_A", "CN"]
    return [normalized_market]


def daily_bar_symbol_aliases(symbol: str) -> list[str]:
    normalized_symbol = symbol.strip()
    if normalized_symbol.endswith(".SS"):
        return [normalized_symbol, f"{normalized_symbol[:-3]}.SH"]
    if normalized_symbol.endswith(".SH"):
        return [normalized_symbol, f"{normalized_symbol[:-3]}.SS"]
    return [normalized_symbol]


def execute_strategy_code(
    code: str,
    context: PythonBacktestContext,
) -> dict[str, Any]:
    module = build_wealthquant_module(context)
    previous_module = sys.modules.get("wealthquant")
    sys.modules["wealthquant"] = module
    namespace: dict[str, Any] = {
        "__builtins__": safe_builtins(),
        "context": context,
    }
    try:
        exec(compile(code, "<wealthquant-python-strategy>", "exec"), namespace)
    finally:
        if previous_module is None:
            sys.modules.pop("wealthquant", None)
        else:
            sys.modules["wealthquant"] = previous_module
    return namespace


def build_wealthquant_module(context: PythonBacktestContext) -> ModuleType:
    module = ModuleType("wealthquant")
    module.history = context.history  # type: ignore[attr-defined]
    module.attribute_history = context.attribute_history  # type: ignore[attr-defined]
    module.get_current_data = context.get_current_data  # type: ignore[attr-defined]
    module.get_price = context.get_price  # type: ignore[attr-defined]
    module.data_item = context.data_item  # type: ignore[attr-defined]
    module.data_items = context.data_item  # type: ignore[attr-defined]
    module.llm_factor = context.llm_factor  # type: ignore[attr-defined]
    module.parameter = context.parameter  # type: ignore[attr-defined]
    module.set_benchmark = context.set_benchmark  # type: ignore[attr-defined]
    module.set_commission = context.set_commission  # type: ignore[attr-defined]
    module.set_slippage = context.set_slippage  # type: ignore[attr-defined]
    module.order_target = context.order_target  # type: ignore[attr-defined]
    module.order_shares = context.order_shares  # type: ignore[attr-defined]
    module.order_target_value = context.order_target_value  # type: ignore[attr-defined]
    module.order_target_percent = context.order_target_percent  # type: ignore[attr-defined]
    module.order_value = context.order_value  # type: ignore[attr-defined]
    module.record = context.record  # type: ignore[attr-defined]
    module.record_factor = context.record_factor  # type: ignore[attr-defined]
    module.run_daily = context.run_daily  # type: ignore[attr-defined]
    module.run_weekly = context.run_weekly  # type: ignore[attr-defined]
    module.run_monthly = context.run_monthly  # type: ignore[attr-defined]
    return module


def safe_builtins() -> dict[str, Any]:
    def safe_import(
        name: str,
        globals_: Any = None,
        locals_: Any = None,
        fromlist: Any = (),
        level: int = 0,
    ) -> ModuleType:
        _ = globals_, locals_, fromlist
        allowed_modules = {"wealthquant", "math", "statistics", "pandas", "numpy"}
        top_level_module = name.split(".", maxsplit=1)[0]
        if level != 0 or top_level_module not in allowed_modules:
            raise ImportError(f"暂不允许导入模块：{name}")
        if name == "math":
            return math
        if name == "statistics":
            return statistics
        if name == "wealthquant":
            return sys.modules[name]
        return importlib.import_module(name)

    def safe_print(
        *values: object,
        sep: str = " ",
        end: str = "\n",
        flush: bool = False,
    ) -> None:
        # 不接受 file 参数，确保策略日志只能进入沙箱受限输出缓冲区。
        print(*values, sep=sep, end=end, flush=flush)

    return {
        "__import__": safe_import,
        "abs": abs,
        "bool": bool,
        "dict": dict,
        "enumerate": enumerate,
        "float": float,
        "int": int,
        "len": len,
        "list": list,
        "max": max,
        "min": min,
        "print": safe_print,
        "range": range,
        "round": round,
        "set": set,
        "str": str,
        "sum": sum,
        "tuple": tuple,
        "zip": zip,
    }


def callable_from_namespace(
    namespace: dict[str, Any],
    name: str,
) -> Callable[..., Any] | None:
    value = namespace.get(name)
    return value if callable(value) else None


def trading_dates(bars_by_symbol: dict[str, list[PythonDailyBar]]) -> list[date]:
    return sorted({row.trade_date for rows in bars_by_symbol.values() for row in rows})


def build_current_data(
    bars_by_symbol: dict[str, list[PythonDailyBar]],
    trade_date: date,
) -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = {}
    for symbol, rows in bars_by_symbol.items():
        row = next((candidate for candidate in rows if candidate.trade_date == trade_date), None)
        if row is not None:
            data[symbol] = bar_to_dict(row)
    return data


def build_open_data(
    bars_by_symbol: dict[str, list[PythonDailyBar]],
    trade_date: date,
) -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = {}
    for symbol, rows in bars_by_symbol.items():
        row = next((candidate for candidate in rows if candidate.trade_date == trade_date), None)
        if row is not None:
            data[symbol] = {
                "trade_date": row.trade_date,
                "open": row.open,
                "high": row.open,
                "low": row.open,
                "close": row.open,
                "volume": 0,
                "amount": Decimal("0"),
            }
    return data


def build_previous_close_data(
    bars_by_symbol: dict[str, list[PythonDailyBar]],
    trade_date: date,
) -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = {}
    for symbol, rows in bars_by_symbol.items():
        previous_rows = [row for row in rows if row.trade_date < trade_date]
        if not previous_rows:
            continue
        row = previous_rows[-1]
        data[symbol] = {
            "trade_date": row.trade_date,
            "open": row.close,
            "high": row.close,
            "low": row.close,
            "close": row.close,
            "volume": 0,
            "amount": Decimal("0"),
        }
    return data


def bar_to_dict(row: PythonDailyBar) -> dict[str, Any]:
    return {
        "trade_date": row.trade_date,
        "open": row.open,
        "high": row.high,
        "low": row.low,
        "close": row.close,
        "volume": row.volume,
        "amount": row.amount,
    }


def current_data_from_bar(symbol: str, values: dict[str, Any]) -> PythonCurrentData:
    open_price = Decimal(str(values["open"]))
    close_price = Decimal(str(values["close"]))
    amount = quantize_money(Decimal(str(values["amount"])))
    return PythonCurrentData(
        security=symbol,
        symbol=symbol,
        day_open=open_price,
        open=open_price,
        high=Decimal(str(values["high"])),
        low=Decimal(str(values["low"])),
        close=close_price,
        last_price=close_price,
        volume=int(values["volume"]),
        amount=amount,
        money=amount,
        paused=False,
        is_st=False,
    )


def value_from_bar(row: PythonDailyBar, field_name: str) -> Any:
    if field_name == "trade_date":
        return row.trade_date
    if field_name in {"open", "high", "low", "close", "volume", "amount"}:
        return getattr(row, field_name)
    raise ValueError(f"行情字段不存在：{field_name}")


def serializable_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def data_item_snapshot_matches(
    record: PythonDataItemSnapshot,
    *,
    current_date: date,
    market: str,
    key_filters: dict[str, object],
) -> bool:
    decision_at = datetime.combine(
        current_date,
        time(hour=9, minute=15),
        tzinfo=ZoneInfo("Asia/Shanghai"),
    )
    if (
        normalize_snapshot_datetime(record.effective_at) > decision_at
        or normalize_snapshot_datetime(record.known_at) > decision_at
    ):
        return False
    record_market = record.record_key.get("market") or record.values.get("market")
    if record_market is not None and str(record_market) != market:
        return False
    row = data_item_snapshot_to_row(record)
    return all(str(row.get(field, "")) == str(value) for field, value in key_filters.items())


def data_item_version_order(
    record: PythonDataItemSnapshot,
) -> tuple[datetime, datetime, datetime, str]:
    return (
        normalize_snapshot_datetime(record.effective_at),
        normalize_snapshot_datetime(record.known_at),
        normalize_snapshot_datetime(record.ingested_at),
        record.source_hash,
    )


def normalize_snapshot_datetime(value: datetime) -> datetime:
    china_timezone = ZoneInfo("Asia/Shanghai")
    return (
        value.replace(tzinfo=china_timezone)
        if value.tzinfo is None
        else value.astimezone(china_timezone)
    )


def data_item_snapshot_to_row(record: PythonDataItemSnapshot) -> dict[str, Any]:
    row: dict[str, Any] = {
        "data_item_code": record.data_item_code,
        "provider_code": record.provider_code,
        "observed_at": record.observed_at.isoformat(),
        "effective_at": record.effective_at.isoformat(),
        "known_at": record.known_at.isoformat(),
        "ingested_at": record.ingested_at.isoformat(),
        "source_hash": record.source_hash,
    }
    row.update({key: serializable_value(value) for key, value in record.record_key.items()})
    row.update({key: serializable_value(value) for key, value in record.values.items()})
    return row


def data_item_record_to_row(record: DataItemRecord) -> dict[str, Any]:
    return data_item_snapshot_to_row(data_item_record_to_snapshot(record))


def build_python_metrics(
    *,
    initial_cash: Decimal,
    final_equity: Decimal,
    equity_points: list[PythonEquityPoint],
    trades: list[PythonTrade],
    benchmark_symbol: str | None = None,
    benchmark_bars: list[PythonDailyBar] | None = None,
) -> dict[str, Any]:
    total_return = (
        Decimal("0")
        if initial_cash == Decimal("0")
        else quantize_money((final_equity - initial_cash) / initial_cash)
    )
    peak = initial_cash
    max_drawdown = Decimal("0")
    for point in equity_points:
        peak = max(peak, point.total_equity)
        if peak > Decimal("0"):
            drawdown = quantize_money((peak - point.total_equity) / peak)
            max_drawdown = max(max_drawdown, drawdown)
    daily_returns = [float(point.daily_return) for point in equity_points]
    annualized_return = calculate_annualized_return(
        initial_cash=initial_cash,
        final_equity=final_equity,
        periods=len(equity_points),
    )
    annualized_volatility = calculate_annualized_volatility(daily_returns)
    sharpe_ratio = (
        0.0
        if annualized_volatility == 0
        else round_metric((statistics.mean(daily_returns) * math.sqrt(252)) / annualized_volatility)
    )
    realized_pnls = calculate_realized_trade_pnls(trades)
    wins = [pnl for pnl in realized_pnls if pnl > Decimal("0")]
    losses = [pnl for pnl in realized_pnls if pnl < Decimal("0")]
    gross_profit = sum(wins, Decimal("0"))
    gross_loss = abs(sum(losses, Decimal("0")))
    profit_factor = calculate_profit_factor(gross_profit=gross_profit, gross_loss=gross_loss)
    total_commission = quantize_money(sum((trade.commission for trade in trades), Decimal("0")))
    calmar_ratio = calculate_ratio(
        numerator=Decimal(str(annualized_return)),
        denominator=max_drawdown,
    )
    return_drawdown_ratio = calculate_ratio(
        numerator=total_return,
        denominator=max_drawdown,
    )
    metrics = {
        "final_equity": str(final_equity),
        "total_return": str(total_return),
        "max_drawdown": str(max_drawdown),
        "trade_count": len(trades),
        "total_commission": str(total_commission),
        "annualized_return": annualized_return,
        "annualized_volatility": annualized_volatility,
        "sharpe_ratio": sharpe_ratio,
        "win_rate": round_metric(len(wins) / len(realized_pnls)) if realized_pnls else 0.0,
        "profit_factor": profit_factor,
        "calmar_ratio": calmar_ratio,
        "return_drawdown_ratio": return_drawdown_ratio,
        "daily_var_95": calculate_daily_var(daily_returns, confidence=0.95),
        "daily_cvar_95": calculate_daily_cvar(daily_returns, confidence=0.95),
        "max_market_exposure": calculate_max_market_exposure(equity_points),
        "average_daily_turnover": calculate_average_daily_turnover(
            trades=trades,
            equity_points=equity_points,
        ),
    }
    if benchmark_symbol is not None:
        metrics.update(
            build_benchmark_metrics(
                benchmark_symbol=benchmark_symbol,
                benchmark_bars=benchmark_bars or [],
                equity_points=equity_points,
                total_return=total_return,
                annualized_return=annualized_return,
                strategy_daily_returns=daily_returns,
            )
        )
    return metrics


def enrich_equity_points(
    equity_points: list[PythonEquityPoint],
    *,
    initial_cash: Decimal,
    benchmark_bars: list[PythonDailyBar],
) -> list[PythonEquityPoint]:
    if not equity_points:
        return []
    benchmark_closes = align_benchmark_closes(
        dates=[point.trade_date for point in equity_points],
        benchmark_bars=benchmark_bars,
    )
    benchmark_start = next(
        (close for close in benchmark_closes if close is not None and close > 0),
        None,
    )
    peak = initial_cash
    enriched: list[PythonEquityPoint] = []
    for point, benchmark_close in zip(
        equity_points,
        benchmark_closes,
        strict=True,
    ):
        peak = max(peak, point.total_equity)
        cumulative_return = (
            Decimal("0")
            if initial_cash <= 0
            else quantize_money(point.total_equity / initial_cash - Decimal("1"))
        )
        drawdown = (
            Decimal("0") if peak <= 0 else quantize_money(point.total_equity / peak - Decimal("1"))
        )
        benchmark_cumulative_return = (
            None
            if benchmark_start is None or benchmark_close is None or benchmark_close <= 0
            else quantize_money(benchmark_close / benchmark_start - Decimal("1"))
        )
        benchmark_equity = (
            None
            if benchmark_cumulative_return is None
            else quantize_money(initial_cash * (Decimal("1") + benchmark_cumulative_return))
        )
        enriched.append(
            PythonEquityPoint(
                trade_date=point.trade_date,
                cash=point.cash,
                market_value=point.market_value,
                total_equity=point.total_equity,
                daily_return=point.daily_return,
                positions=point.positions,
                cumulative_return=cumulative_return,
                drawdown=drawdown,
                benchmark_equity=benchmark_equity,
                benchmark_cumulative_return=benchmark_cumulative_return,
            )
        )
    return enriched


def build_benchmark_metrics(
    *,
    benchmark_symbol: str,
    benchmark_bars: list[PythonDailyBar],
    equity_points: list[PythonEquityPoint],
    total_return: Decimal,
    annualized_return: float,
    strategy_daily_returns: list[float],
) -> dict[str, Any]:
    benchmark_closes = align_benchmark_closes(
        dates=[point.trade_date for point in equity_points],
        benchmark_bars=benchmark_bars,
    )
    observed_closes = [close for close in benchmark_closes if close is not None]
    if len(observed_closes) < 2 or observed_closes[0] <= Decimal("0"):
        return {
            "benchmark_symbol": benchmark_symbol,
            "benchmark_return": "0",
            "benchmark_annualized_return": 0.0,
            "excess_return": str(total_return),
            "information_ratio": 0.0,
            "beta": 0.0,
            "alpha": annualized_return,
            "benchmark_observation_count": len(observed_closes),
        }

    benchmark_return = quantize_money(
        (observed_closes[-1] - observed_closes[0]) / observed_closes[0]
    )
    benchmark_daily_returns = calculate_benchmark_daily_returns(benchmark_closes)
    benchmark_annualized_return = calculate_annualized_return(
        initial_cash=observed_closes[0],
        final_equity=observed_closes[-1],
        periods=len(observed_closes),
    )
    beta = calculate_beta(strategy_daily_returns, benchmark_daily_returns)
    alpha = round_metric(annualized_return - beta * benchmark_annualized_return)
    return {
        "benchmark_symbol": benchmark_symbol,
        "benchmark_return": str(benchmark_return),
        "benchmark_annualized_return": benchmark_annualized_return,
        "excess_return": str(quantize_money(total_return - benchmark_return)),
        "information_ratio": calculate_information_ratio(
            strategy_daily_returns,
            benchmark_daily_returns,
        ),
        "beta": beta,
        "alpha": alpha,
        "benchmark_observation_count": len(observed_closes),
    }


def align_benchmark_closes(
    *,
    dates: list[date],
    benchmark_bars: list[PythonDailyBar],
) -> list[Decimal | None]:
    sorted_bars = sorted(benchmark_bars, key=lambda row: row.trade_date)
    closes: list[Decimal | None] = []
    latest_close: Decimal | None = None
    bar_index = 0
    for trade_date in dates:
        while bar_index < len(sorted_bars) and sorted_bars[bar_index].trade_date <= trade_date:
            latest_close = sorted_bars[bar_index].close
            bar_index += 1
        closes.append(latest_close)
    return closes


def calculate_benchmark_daily_returns(closes: list[Decimal | None]) -> list[float]:
    returns: list[float] = []
    previous_close: Decimal | None = None
    for close in closes:
        if close is None or previous_close is None or previous_close <= Decimal("0"):
            returns.append(0.0)
        else:
            returns.append(float(quantize_money((close - previous_close) / previous_close)))
        if close is not None:
            previous_close = close
    return returns


def calculate_annualized_return(
    *,
    initial_cash: Decimal,
    final_equity: Decimal,
    periods: int,
) -> float:
    if initial_cash <= Decimal("0") or final_equity <= Decimal("0") or periods <= 0:
        return 0.0
    total_return_ratio = float(final_equity / initial_cash)
    return round_metric((total_return_ratio ** (252 / periods)) - 1)


def calculate_annualized_volatility(daily_returns: list[float]) -> float:
    if len(daily_returns) < 2:
        return 0.0
    return round_metric(statistics.stdev(daily_returns) * math.sqrt(252))


def calculate_profit_factor(*, gross_profit: Decimal, gross_loss: Decimal) -> float:
    if gross_loss > Decimal("0"):
        return round_metric(float(gross_profit / gross_loss))
    if gross_profit > Decimal("0"):
        return round_metric(float(gross_profit))
    return 0.0


def calculate_ratio(*, numerator: Decimal, denominator: Decimal) -> float:
    if denominator == Decimal("0"):
        return round_metric(float(numerator)) if numerator > Decimal("0") else 0.0
    return round_metric(float(numerator / denominator))


def calculate_daily_var(daily_returns: list[float], *, confidence: float) -> float:
    if not daily_returns:
        return 0.0
    sorted_returns = sorted(daily_returns)
    tail_probability = max(0.0, min(1.0, 1 - confidence))
    index = max(0, min(len(sorted_returns) - 1, int(tail_probability * len(sorted_returns))))
    return round_metric(abs(min(sorted_returns[index], 0.0)))


def calculate_daily_cvar(daily_returns: list[float], *, confidence: float) -> float:
    if not daily_returns:
        return 0.0
    sorted_returns = sorted(daily_returns)
    tail_probability = max(0.0, min(1.0, 1 - confidence))
    cutoff_index = max(0, min(len(sorted_returns) - 1, int(tail_probability * len(sorted_returns))))
    tail_returns = sorted_returns[: cutoff_index + 1]
    tail_losses = [abs(value) for value in tail_returns if value < 0]
    if not tail_losses:
        return 0.0
    return round_metric(sum(tail_losses) / len(tail_losses))


def calculate_max_market_exposure(equity_points: list[PythonEquityPoint]) -> float:
    exposures = [
        float(point.market_value / point.total_equity)
        for point in equity_points
        if point.total_equity > Decimal("0")
    ]
    return round_metric(max(exposures, default=0.0))


def calculate_average_daily_turnover(
    *,
    trades: list[PythonTrade],
    equity_points: list[PythonEquityPoint],
) -> float:
    if not equity_points:
        return 0.0
    equity_by_date = {
        point.trade_date: point.total_equity
        for point in equity_points
        if point.total_equity > Decimal("0")
    }
    turnover_by_date: dict[date, Decimal] = {}
    for trade in trades:
        turnover_by_date[trade.trade_date] = turnover_by_date.get(
            trade.trade_date,
            Decimal("0"),
        ) + abs(trade.gross_amount)
    daily_turnovers = [
        float(turnover / equity_by_date[trade_date])
        for trade_date, turnover in turnover_by_date.items()
        if equity_by_date.get(trade_date, Decimal("0")) > Decimal("0")
    ]
    if not daily_turnovers:
        return 0.0
    return round_metric(sum(daily_turnovers) / len(equity_points))


def calculate_information_ratio(
    strategy_returns: list[float],
    benchmark_returns: list[float],
) -> float:
    active_returns = [
        strategy_return - benchmark_return
        for strategy_return, benchmark_return in zip(
            strategy_returns,
            benchmark_returns,
            strict=False,
        )
    ]
    if len(active_returns) < 2:
        return 0.0
    active_volatility = statistics.stdev(active_returns)
    if active_volatility == 0:
        return 0.0
    return round_metric(statistics.mean(active_returns) * math.sqrt(252) / active_volatility)


def calculate_beta(strategy_returns: list[float], benchmark_returns: list[float]) -> float:
    paired_returns = list(zip(strategy_returns, benchmark_returns, strict=False))
    if len(paired_returns) < 2:
        return 0.0
    strategy_mean = statistics.mean(strategy_returns)
    benchmark_mean = statistics.mean(benchmark_returns)
    covariance = sum(
        (strategy_return - strategy_mean) * (benchmark_return - benchmark_mean)
        for strategy_return, benchmark_return in paired_returns
    )
    benchmark_variance = sum(
        (benchmark_return - benchmark_mean) ** 2 for _, benchmark_return in paired_returns
    )
    if benchmark_variance == 0:
        return 0.0
    return round_metric(covariance / benchmark_variance)


def calculate_realized_trade_pnls(trades: list[PythonTrade]) -> list[Decimal]:
    open_lots: dict[str, list[tuple[int, Decimal]]] = {}
    realized_pnls: list[Decimal] = []
    for trade in trades:
        lots = open_lots.setdefault(trade.symbol, [])
        if trade.side == "buy":
            per_share_cost = trade.price + (trade.commission / trade.quantity)
            lots.append((trade.quantity, per_share_cost))
            continue

        remaining_quantity = trade.quantity
        realized_pnl = -trade.commission
        while remaining_quantity > 0 and lots:
            lot_quantity, lot_price = lots.pop(0)
            matched_quantity = min(remaining_quantity, lot_quantity)
            realized_pnl += (trade.price - lot_price) * matched_quantity
            remaining_quantity -= matched_quantity
            if lot_quantity > matched_quantity:
                lots.insert(0, (lot_quantity - matched_quantity, lot_price))
        if realized_pnl != Decimal("0"):
            realized_pnls.append(quantize_money(realized_pnl))
    return realized_pnls


def round_metric(value: float) -> float:
    if not math.isfinite(value):
        return 0.0
    return round(value, 6)
