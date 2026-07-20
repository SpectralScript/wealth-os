from __future__ import annotations

from collections import Counter
from decimal import Decimal
from importlib.metadata import version
from typing import Any

import numpy as np
import pandas as pd
import vectorbt as vbt

from app.backtesting.contracts import ENGINE_COMPARISON_CONTRACT
from app.backtesting.python_runner import (
    PythonBacktestResult,
    PythonResearchSnapshot,
)

VECTORBT_REPLAY_ENGINE = "vectorbt-order-replay-v1"
CANONICAL_EVENT_ENGINE = "python_research_v1"
FINAL_EQUITY_RELATIVE_TOLERANCE = Decimal("0.0001")
TOTAL_RETURN_BPS_TOLERANCE = Decimal("1")
MAX_DAILY_EQUITY_RELATIVE_TOLERANCE = Decimal("0.0001")


def compare_event_run_with_vectorbt(
    *,
    event_run: PythonBacktestResult,
    snapshot: PythonResearchSnapshot,
) -> dict[str, Any]:
    unsupported_reasons = replay_unsupported_reasons(event_run)
    if unsupported_reasons:
        return unsupported_comparison(event_run, unsupported_reasons)

    index = pd.DatetimeIndex([point.trade_date for point in event_run.equity])
    columns = list(event_run.symbols)
    try:
        close = build_close_frame(
            snapshot,
            symbols=columns,
            dates=[point.trade_date for point in event_run.equity],
        )
    except ValueError as exc:
        return unsupported_comparison(event_run, [str(exc)])
    size = pd.DataFrame(np.nan, index=index, columns=columns, dtype=float)
    price = pd.DataFrame(np.inf, index=index, columns=columns, dtype=float)
    fees = pd.DataFrame(0.0, index=index, columns=columns, dtype=float)
    for trade in event_run.trades:
        timestamp = pd.Timestamp(trade.trade_date)
        signed_quantity = trade.quantity if trade.side == "buy" else -trade.quantity
        size.loc[timestamp, trade.symbol] = float(signed_quantity)
        price.loc[timestamp, trade.symbol] = float(trade.price)
        fees.loc[timestamp, trade.symbol] = (
            float(trade.commission / trade.gross_amount) if trade.gross_amount > 0 else 0.0
        )

    portfolio = vbt.Portfolio.from_orders(
        close,
        size=size,
        size_type="amount",
        direction="longonly",
        price=price,
        fees=fees,
        fixed_fees=0.0,
        slippage=0.0,
        allow_partial=False,
        init_cash=float(event_run.initial_cash),
        cash_sharing=True,
        group_by=True,
        call_seq="auto",
        update_value=True,
        freq="1D",
    )
    candidate_values = portfolio.value()
    if isinstance(candidate_values, pd.DataFrame):
        candidate_values = candidate_values.sum(axis=1)
    event_values = pd.Series(
        [float(point.total_equity) for point in event_run.equity],
        index=index,
        dtype=float,
    )
    aligned_candidate = candidate_values.reindex(index)
    if aligned_candidate.isna().any():
        return unsupported_comparison(
            event_run,
            ["vectorbt 重放未能生成完整的逐日组合权益。"],
        )

    event_final = Decimal(str(event_values.iloc[-1]))
    candidate_final = Decimal(str(aligned_candidate.iloc[-1]))
    final_relative_difference = relative_difference(event_final, candidate_final)
    event_total_return = (
        event_final / event_run.initial_cash - Decimal("1")
        if event_run.initial_cash > 0
        else Decimal("0")
    )
    candidate_total_return = (
        candidate_final / event_run.initial_cash - Decimal("1")
        if event_run.initial_cash > 0
        else Decimal("0")
    )
    total_return_difference_bps = abs(event_total_return - candidate_total_return) * Decimal(
        "10000"
    )
    daily_relative_differences = [
        relative_difference(Decimal(str(event_value)), Decimal(str(candidate_value)))
        for event_value, candidate_value in zip(
            event_values.tolist(),
            aligned_candidate.tolist(),
            strict=True,
        )
    ]
    maximum_daily_equity_relative_difference = max(
        daily_relative_differences,
        default=Decimal("0"),
    )
    candidate_order_count = int(portfolio.orders.count())
    event_trade_count = len(event_run.trades)
    checks = {
        "final_equity_relative": (final_relative_difference <= FINAL_EQUITY_RELATIVE_TOLERANCE),
        "total_return_bps": total_return_difference_bps <= TOTAL_RETURN_BPS_TOLERANCE,
        "maximum_daily_equity_relative": (
            maximum_daily_equity_relative_difference <= MAX_DAILY_EQUITY_RELATIVE_TOLERANCE
        ),
        "order_count": candidate_order_count == event_trade_count,
    }
    status = "passed" if all(checks.values()) else "blocked"
    return {
        "contract": ENGINE_COMPARISON_CONTRACT,
        "status": status,
        "canonical_engine": event_run.engine,
        "candidate_engine": VECTORBT_REPLAY_ENGINE,
        "candidate_package": "vectorbt",
        "candidate_version": version("vectorbt"),
        "replay_mode": "canonical-filled-order-tape",
        "event_trade_count": event_trade_count,
        "candidate_order_count": candidate_order_count,
        "event_final_equity": decimal_string(event_final),
        "candidate_final_equity": decimal_string(candidate_final),
        "differences": {
            "final_equity_relative": decimal_string(final_relative_difference),
            "total_return_bps": decimal_string(total_return_difference_bps),
            "maximum_daily_equity_relative": decimal_string(
                maximum_daily_equity_relative_difference
            ),
            "order_count": candidate_order_count - event_trade_count,
        },
        "tolerances": comparison_tolerances(),
        "checks": checks,
        "unsupported_reasons": [],
        "disclosure": (
            "vectorbt 使用事件引擎生成的已成交订单带重放组合记账；"
            "该比较验证执行与估值一致性，不构成独立信号或防过拟合证据。"
        ),
    }


def aggregate_engine_comparisons(comparisons: list[dict[str, Any]]) -> dict[str, Any]:
    statuses = [str(item.get("status", "unsupported")) for item in comparisons]
    compared = [item for item in comparisons if item.get("status") != "unsupported"]
    unsupported_reasons = sorted(
        {str(reason) for item in comparisons for reason in item.get("unsupported_reasons", [])}
    )
    overall_status = (
        "passed"
        if comparisons
        and len(compared) == len(comparisons)
        and all(status == "passed" for status in statuses)
        else "blocked"
    )
    return {
        "contract": ENGINE_COMPARISON_CONTRACT,
        "status": overall_status,
        "canonical_engine": CANONICAL_EVENT_ENGINE,
        "candidate_engine": VECTORBT_REPLAY_ENGINE,
        "candidate_package": "vectorbt",
        "candidate_version": version("vectorbt"),
        "replay_mode": "canonical-filled-order-tape",
        "fold_count": len(comparisons),
        "compared_fold_count": len(compared),
        "passed_fold_count": statuses.count("passed"),
        "blocked_fold_count": len(comparisons) - statuses.count("passed"),
        "event_trade_count": sum(int(item.get("event_trade_count", 0)) for item in comparisons),
        "candidate_order_count": sum(
            int(item.get("candidate_order_count", 0)) for item in comparisons
        ),
        "maximum_differences": {
            key: maximum_comparison_difference(compared, key)
            for key in (
                "final_equity_relative",
                "total_return_bps",
                "maximum_daily_equity_relative",
                "order_count",
            )
        },
        "tolerances": comparison_tolerances(),
        "unsupported_reasons": unsupported_reasons,
        "folds": comparisons,
        "disclosure": (
            "vectorbt 重放规范成交带，用于发现两套组合记账、费用和逐日估值语义漂移；"
            "策略信号仍由事件引擎生成，向量化参数扫描需要单独的纯信号契约。"
        ),
    }


def replay_unsupported_reasons(event_run: PythonBacktestResult) -> list[str]:
    reasons: list[str] = []
    if not event_run.equity:
        reasons.append("事件引擎没有逐日权益，无法执行 vectorbt 重放。")
    if not event_run.trades:
        reasons.append("事件引擎没有成交，无法比较订单重放。")
    duplicate_counts = Counter((trade.trade_date, trade.symbol) for trade in event_run.trades)
    if any(count > 1 for count in duplicate_counts.values()):
        reasons.append("同一交易日同一证券存在多笔成交，当前重放契约无法保持逐笔费用顺序。")
    if any(trade.symbol not in event_run.symbols for trade in event_run.trades):
        reasons.append("成交证券不在事件运行标的范围内。")
    return reasons


def build_close_frame(
    snapshot: PythonResearchSnapshot,
    *,
    symbols: list[str],
    dates: list[Any],
) -> pd.DataFrame:
    rows: dict[str, list[float]] = {}
    for symbol in symbols:
        close_by_date = {
            row.trade_date: float(row.close) for row in snapshot.bars_by_symbol.get(symbol, [])
        }
        missing_dates = [trade_date for trade_date in dates if trade_date not in close_by_date]
        if missing_dates:
            raise ValueError(f"vectorbt 重放缺少 {symbol} 的 {len(missing_dates)} 个收盘估值点。")
        rows[symbol] = [close_by_date[trade_date] for trade_date in dates]
    return pd.DataFrame(rows, index=pd.DatetimeIndex(dates), dtype=float)


def unsupported_comparison(
    event_run: PythonBacktestResult,
    reasons: list[str],
) -> dict[str, Any]:
    return {
        "contract": ENGINE_COMPARISON_CONTRACT,
        "status": "unsupported",
        "canonical_engine": event_run.engine,
        "candidate_engine": VECTORBT_REPLAY_ENGINE,
        "candidate_package": "vectorbt",
        "candidate_version": version("vectorbt"),
        "replay_mode": "canonical-filled-order-tape",
        "event_trade_count": len(event_run.trades),
        "candidate_order_count": 0,
        "event_final_equity": decimal_string(event_run.final_equity),
        "candidate_final_equity": None,
        "differences": {},
        "tolerances": comparison_tolerances(),
        "checks": {},
        "unsupported_reasons": reasons,
        "disclosure": (
            "本 Fold 无法在当前 vectorbt 订单重放契约下可靠比较，"
            "因此按阻断处理，不回退为单引擎通过。"
        ),
    }


def comparison_tolerances() -> dict[str, Any]:
    return {
        "final_equity_relative": decimal_string(FINAL_EQUITY_RELATIVE_TOLERANCE),
        "total_return_bps": decimal_string(TOTAL_RETURN_BPS_TOLERANCE),
        "maximum_daily_equity_relative": decimal_string(MAX_DAILY_EQUITY_RELATIVE_TOLERANCE),
        "order_count": 0,
    }


def maximum_comparison_difference(
    comparisons: list[dict[str, Any]],
    key: str,
) -> str | int:
    values = [Decimal(str(item.get("differences", {}).get(key, 0))) for item in comparisons]
    maximum = max((abs(value) for value in values), default=Decimal("0"))
    if key == "order_count":
        return int(maximum)
    return decimal_string(maximum)


def relative_difference(reference: Decimal, candidate: Decimal) -> Decimal:
    if reference == 0:
        return abs(candidate)
    return abs(candidate - reference) / abs(reference)


def decimal_string(value: Decimal) -> str:
    if not value.is_finite():
        return "0"
    return format(value.quantize(Decimal("0.00000001")), "f")
