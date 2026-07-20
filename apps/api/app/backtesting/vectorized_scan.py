from __future__ import annotations

import math
import statistics
from collections import Counter
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd
import vectorbt as vbt

from app.backtesting.contracts import (
    POINT_IN_TIME_AUDIT_CONTRACT,
    SIGNAL_COMPARISON_CONTRACT,
    TARGET_WEIGHT_CONTRACT,
    VECTOR_SCAN_ENGINE,
)
from app.backtesting.engine_comparison import compare_event_run_with_vectorbt
from app.backtesting.python_runner import (
    PythonBacktestContext,
    PythonBacktestResult,
    PythonResearchSnapshot,
    callable_from_namespace,
    execute_strategy_code,
    expand_parameter_grid,
    metric_sort_value,
    run_python_backtest_from_snapshot,
)
from app.schemas.backtest import (
    PythonBacktestDataDependencyRead,
    PythonBacktestRunRead,
    PythonEngineComparisonFoldRead,
    PythonPointInTimeAuditRead,
    PythonVectorizedParameterScanCandidateRead,
    PythonVectorizedParameterScanRead,
    PythonVectorizedSignalComparisonRead,
    PythonVectorizedTargetWeightPointRead,
)

WEIGHT_TOLERANCE = Decimal("0.00000001")
TRADING_DAYS_PER_YEAR = 252


def run_python_vectorized_parameter_scan_from_snapshot(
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
    shortlist_size: int,
    snapshot: PythonResearchSnapshot,
) -> PythonVectorizedParameterScanRead:
    frames, calendar = build_market_frames(
        snapshot,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
    )
    candidates: list[dict[str, Any]] = []
    for candidate_parameters in expand_parameter_grid(parameters, parameter_grid):
        weights, context = evaluate_target_weights(
            code=code,
            market=market,
            symbols=symbols,
            start_date=start_date,
            end_date=end_date,
            initial_cash=initial_cash,
            parameters=candidate_parameters,
            snapshot=snapshot,
            frames=frames,
            calendar=calendar,
        )
        candidates.append(
            {
                "parameters": candidate_parameters,
                "weights": weights,
                "context": context,
                "vector_metrics": run_vectorbt_target_weight_backtest(
                    weights=weights,
                    frames=frames,
                    initial_cash=initial_cash,
                    context=context,
                    snapshot=snapshot,
                    calendar=calendar,
                ),
            }
        )

    fast_sorted = sorted(
        candidates,
        key=lambda item: metric_sort_value(item["vector_metrics"], sort_metric),
        reverse=True,
    )
    for fast_rank, candidate in enumerate(fast_sorted, start=1):
        candidate["fast_rank"] = fast_rank

    shortlist = fast_sorted[: min(shortlist_size, len(fast_sorted))]
    for candidate in shortlist:
        event_run = run_python_backtest_from_snapshot(
            name=f"{name} · 精确复排",
            code=code,
            market=market,
            symbols=symbols,
            start_date=start_date,
            end_date=end_date,
            initial_cash=initial_cash,
            data_items=data_items,
            parameters=candidate["parameters"],
            snapshot=snapshot,
        )
        candidate["event_run"] = event_run
        candidate["signal_comparison"] = compare_target_weight_signals(
            weights=candidate["weights"],
            event_run=event_run,
            calendar=calendar,
        )

    exact_sorted = sorted(
        shortlist,
        key=lambda item: metric_sort_value(item["event_run"].metrics, sort_metric),
        reverse=True,
    )
    for exact_rank, candidate in enumerate(exact_sorted, start=1):
        candidate["exact_rank"] = exact_rank
    selected = exact_sorted[0]
    point_in_time_audit = audit_target_weights_point_in_time(
        code=code,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        parameters=selected["parameters"],
        snapshot=snapshot,
        frames=frames,
        calendar=calendar,
        full_weights=selected["weights"],
    )
    order_replay = compare_event_run_with_vectorbt(
        event_run=selected["event_run"],
        snapshot=snapshot,
    )
    signal_comparison = selected["signal_comparison"]
    findings = build_contract_findings(
        point_in_time_audit=point_in_time_audit,
        signal_comparison=signal_comparison,
        order_replay=order_replay,
    )
    contract_status = (
        "blocked" if any(item["severity"] == "blocking" for item in findings) else "passed"
    )
    exact_ranks = {
        parameter_key(candidate["parameters"]): candidate["exact_rank"]
        for candidate in exact_sorted
    }
    serialized_candidates = [
        PythonVectorizedParameterScanCandidateRead(
            fast_rank=candidate["fast_rank"],
            exact_rank=exact_ranks.get(parameter_key(candidate["parameters"])),
            parameters=candidate["parameters"],
            vector_metrics=candidate["vector_metrics"],
            event_metrics=(candidate["event_run"].metrics if "event_run" in candidate else None),
            event_run=(
                PythonBacktestRunRead.model_validate(candidate["event_run"])
                if "event_run" in candidate
                else None
            ),
            signal_comparison=(
                PythonVectorizedSignalComparisonRead.model_validate(candidate["signal_comparison"])
                if "signal_comparison" in candidate
                else None
            ),
        )
        for candidate in fast_sorted
    ]
    return PythonVectorizedParameterScanRead(
        id=str(uuid4()),
        name=name,
        status="completed",
        engine=VECTOR_SCAN_ENGINE,
        contract=TARGET_WEIGHT_CONTRACT,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        data_items=data_items,
        data_dependencies=[
            PythonBacktestDataDependencyRead.model_validate(item, from_attributes=True)
            for item in snapshot.data_dependencies
        ],
        parameters=parameters,
        parameter_grid=parameter_grid,
        sort_metric=sort_metric,
        shortlist_size=len(shortlist),
        candidate_count=len(fast_sorted),
        exact_candidate_count=len(exact_sorted),
        best_parameters=selected["parameters"],
        cost_model=build_cost_model(selected["context"]),
        point_in_time_audit=PythonPointInTimeAuditRead.model_validate(point_in_time_audit),
        signal_comparison=PythonVectorizedSignalComparisonRead.model_validate(signal_comparison),
        order_replay=PythonEngineComparisonFoldRead.model_validate(order_replay),
        contract_status=contract_status,
        promotion_eligible=False,
        findings=findings,
        selected_target_weights=serialize_target_weights(selected["weights"]),
        results=serialized_candidates,
        summary=(
            f"向量化快速扫描完成：筛选 {len(fast_sorted)} 组参数，"
            f"事件引擎精确复排 {len(exact_sorted)} 组，"
            f"双路径契约{'通过' if contract_status == 'passed' else '被阻断'}。"
        ),
        disclosure=(
            "本结果是全样本探索性筛选，不是样本外晋级证据。vectorbt 快速阶段使用"
            "小数目标仓位与按比例成本近似；最终排序、整手约束、最低佣金、成交与"
            "估值均以 WealthQuant 事件引擎为准。"
        ),
    )


def build_market_frames(
    snapshot: PythonResearchSnapshot,
    *,
    symbols: list[str],
    start_date: date,
    end_date: date,
) -> tuple[dict[str, pd.DataFrame], list[date]]:
    if not symbols:
        raise ValueError("向量化扫描至少需要一个研究标的。")
    dates_by_symbol: dict[str, list[date]] = {}
    rows_by_symbol: dict[str, dict[date, Any]] = {}
    for symbol in symbols:
        rows = [
            row
            for row in snapshot.bars_by_symbol.get(symbol, [])
            if start_date <= row.trade_date <= end_date
        ]
        if not rows:
            raise ValueError(f"向量化扫描缺少 {symbol} 的日线数据。")
        rows_by_symbol[symbol] = {row.trade_date: row for row in rows}
        dates_by_symbol[symbol] = sorted(rows_by_symbol[symbol])
    first_dates = dates_by_symbol[symbols[0]]
    for symbol in symbols[1:]:
        if dates_by_symbol[symbol] != first_dates:
            raise ValueError(
                "向量化组合扫描要求所有标的具有完全一致的交易日历；"
                f"{symbol} 与 {symbols[0]} 的行情日期不一致。"
            )
    if len(first_dates) < 2:
        raise ValueError("向量化扫描至少需要两个完整交易日。")
    index = pd.DatetimeIndex(first_dates, name="trade_date")
    frames: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        frames[symbol] = pd.DataFrame(
            {
                "open": [float(rows_by_symbol[symbol][item].open) for item in first_dates],
                "high": [float(rows_by_symbol[symbol][item].high) for item in first_dates],
                "low": [float(rows_by_symbol[symbol][item].low) for item in first_dates],
                "close": [float(rows_by_symbol[symbol][item].close) for item in first_dates],
                "volume": [float(rows_by_symbol[symbol][item].volume) for item in first_dates],
                "amount": [float(rows_by_symbol[symbol][item].amount) for item in first_dates],
            },
            index=index,
        )
    return frames, first_dates


def evaluate_target_weights(
    *,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    parameters: dict[str, Any],
    snapshot: PythonResearchSnapshot,
    frames: dict[str, pd.DataFrame],
    calendar: list[date],
) -> tuple[pd.DataFrame, PythonBacktestContext]:
    context, builder = load_target_weight_builder(
        code=code,
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        parameters=parameters,
        snapshot=snapshot,
    )
    raw_weights = builder(copy_market_frames(frames), dict(parameters))
    return normalize_target_weights(
        raw_weights,
        symbols=symbols,
        calendar=calendar,
    ), context


def load_target_weight_builder(
    *,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    parameters: dict[str, Any],
    snapshot: PythonResearchSnapshot,
) -> tuple[PythonBacktestContext, Callable[..., Any]]:
    context = PythonBacktestContext(
        market=market,
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        initial_cash=initial_cash,
        parameters=dict(parameters),
        bars_by_symbol={symbol: list(rows) for symbol, rows in snapshot.bars_by_symbol.items()},
        data_item_records=snapshot.data_item_records,
        instrument_ids_by_symbol=dict(snapshot.instrument_ids_by_symbol),
    )
    namespace = execute_strategy_code(code, context)
    initialize = callable_from_namespace(namespace, "initialize")
    if initialize is not None:
        initialize(context)
    builder = callable_from_namespace(namespace, "build_target_weights")
    if builder is None:
        raise ValueError(
            "向量化快速扫描要求策略显式定义 build_target_weights(data, parameters) 纯目标权重函数。"
        )
    return context, builder


def normalize_target_weights(
    raw_weights: Any,
    *,
    symbols: list[str],
    calendar: list[date],
) -> pd.DataFrame:
    if isinstance(raw_weights, pd.Series):
        if len(symbols) != 1:
            raise ValueError("多标的策略的纯目标权重函数必须返回 pandas.DataFrame。")
        raw_weights = raw_weights.to_frame(name=symbols[0])
    if not isinstance(raw_weights, pd.DataFrame):
        raise ValueError("build_target_weights 必须返回 pandas.DataFrame 或单标的 Series。")
    if raw_weights.index.has_duplicates:
        raise ValueError("目标权重索引不能包含重复决策日期。")
    if set(raw_weights.columns) != set(symbols) or len(raw_weights.columns) != len(symbols):
        raise ValueError("目标权重列必须与本次研究标的完全一致。")
    try:
        normalized_index = pd.DatetimeIndex(pd.to_datetime(raw_weights.index))
    except Exception as exc:
        raise ValueError("目标权重索引必须可以解析为交易日期。") from exc
    if normalized_index.tz is not None:
        normalized_index = normalized_index.tz_localize(None)
    normalized_index = normalized_index.normalize()
    if normalized_index.has_duplicates:
        raise ValueError("目标权重日期标准化后不能重复。")
    allowed_index = pd.DatetimeIndex(calendar)
    unexpected_dates = normalized_index.difference(allowed_index)
    if not unexpected_dates.empty:
        raise ValueError("目标权重只能使用本次研究区间内的完整交易日。")
    frame = raw_weights.copy()
    frame.index = normalized_index
    frame = frame.loc[:, symbols].sort_index().reindex(allowed_index)
    try:
        frame = frame.astype(float)
    except (TypeError, ValueError) as exc:
        raise ValueError("目标权重必须是数值或空值。") from exc
    finite_or_missing = np.isfinite(frame.to_numpy()) | frame.isna().to_numpy()
    if not bool(finite_or_missing.all()):
        raise ValueError("目标权重不能包含无穷值。")
    observed = frame.stack(future_stack=True)
    if ((observed < -float(WEIGHT_TOLERANCE)) | (observed > 1 + float(WEIGHT_TOLERANCE))).any():
        raise ValueError("个人中低频长仓契约要求每个目标权重位于 0 到 1 之间。")
    row_sums = frame.fillna(0.0).sum(axis=1)
    if (row_sums > 1 + float(WEIGHT_TOLERANCE)).any():
        raise ValueError("同一决策日的组合目标权重合计不能超过 1。")
    return frame


def run_vectorbt_target_weight_backtest(
    *,
    weights: pd.DataFrame,
    frames: dict[str, pd.DataFrame],
    initial_cash: Decimal,
    context: PythonBacktestContext,
    snapshot: PythonResearchSnapshot,
    calendar: list[date],
) -> dict[str, Any]:
    symbols = list(weights.columns)
    close = pd.DataFrame(
        {symbol: frames[symbol]["close"] for symbol in symbols},
        index=weights.index,
    )
    open_price = pd.DataFrame(
        {symbol: frames[symbol]["open"] for symbol in symbols},
        index=weights.index,
    )
    execution_weights = weights.shift(1)
    commission_rate = float(context.commission_bps / Decimal("10000"))
    slippage_rate = float(context.slippage_bps / Decimal("10000"))
    portfolio = vbt.Portfolio.from_orders(
        close,
        size=execution_weights,
        size_type="targetpercent",
        direction="longonly",
        price=open_price,
        fees=commission_rate,
        fixed_fees=0.0,
        slippage=slippage_rate,
        allow_partial=True,
        init_cash=float(initial_cash),
        cash_sharing=True,
        group_by=True,
        call_seq="auto",
        update_value=True,
        freq="1D",
    )
    values = portfolio.value()
    if isinstance(values, pd.DataFrame):
        values = values.sum(axis=1)
    equity_values = [Decimal(str(value)) for value in values.tolist()]
    final_equity = equity_values[-1] if equity_values else initial_cash
    total_return = (
        Decimal("0") if initial_cash <= 0 else (final_equity - initial_cash) / initial_cash
    )
    daily_returns = build_daily_returns(
        initial_cash=initial_cash,
        equity_values=equity_values,
    )
    annualized_return = annualize_return(
        initial_cash=initial_cash,
        final_equity=final_equity,
        periods=len(equity_values),
    )
    annualized_volatility = (
        statistics.stdev(daily_returns) * math.sqrt(TRADING_DAYS_PER_YEAR)
        if len(daily_returns) >= 2
        else 0.0
    )
    sharpe_ratio = (
        0.0
        if annualized_volatility == 0
        else statistics.mean(daily_returns)
        * math.sqrt(TRADING_DAYS_PER_YEAR)
        / annualized_volatility
    )
    max_drawdown = calculate_max_drawdown(
        initial_cash=initial_cash,
        equity_values=equity_values,
    )
    metrics: dict[str, Any] = {
        "observation_count": len(equity_values),
        "final_equity": decimal_string(final_equity),
        "total_return": decimal_string(total_return),
        "annualized_return": round(annualized_return, 6),
        "annualized_volatility": round(annualized_volatility, 6),
        "sharpe_ratio": round(sharpe_ratio, 6),
        "max_drawdown": decimal_string(max_drawdown),
        "trade_count": int(portfolio.orders.count()),
        "commission_bps": decimal_string(context.commission_bps),
        "minimum_commission": decimal_string(context.min_commission),
        "slippage_bps": decimal_string(context.slippage_bps),
        "cost_model_status": "screening_approximation",
    }
    if context.benchmark_symbol is not None:
        metrics.update(
            build_vector_benchmark_metrics(
                snapshot=snapshot,
                benchmark_symbol=context.benchmark_symbol,
                calendar=calendar,
                total_return=total_return,
            )
        )
    return metrics


def compare_target_weight_signals(
    *,
    weights: pd.DataFrame,
    event_run: PythonBacktestResult,
    calendar: list[date],
) -> dict[str, Any]:
    expected = {
        (timestamp.date(), symbol): Decimal(str(value))
        for timestamp, row in weights.iterrows()
        for symbol, value in row.items()
        if not pd.isna(value)
    }
    event_counts = Counter(
        (signal.decision_date, signal.symbol) for signal in event_run.target_weight_signals
    )
    duplicate_signals = [
        signal_key(item) for item, count in sorted(event_counts.items()) if count > 1
    ]
    actual = {
        (signal.decision_date, signal.symbol): signal.target_weight
        for signal in event_run.target_weight_signals
        if event_counts[(signal.decision_date, signal.symbol)] == 1
    }
    missing_signals = [signal_key(item) for item in sorted(expected.keys() - actual.keys())]
    unexpected_signals = [signal_key(item) for item in sorted(actual.keys() - expected.keys())]
    invalid_phase_signals: list[str] = []
    calendar_index = {item: index for index, item in enumerate(calendar)}
    for signal in event_run.target_weight_signals:
        expected_execution_date = (
            calendar[calendar_index[signal.decision_date] + 1]
            if signal.decision_date in calendar_index
            and calendar_index[signal.decision_date] + 1 < len(calendar)
            else None
        )
        if signal.phase not in {"close", "after"}:
            invalid_phase_signals.append(
                f"{signal_key((signal.decision_date, signal.symbol))}|phase={signal.phase}"
            )
        elif signal.execution_date != expected_execution_date:
            invalid_phase_signals.append(
                f"{signal_key((signal.decision_date, signal.symbol))}|"
                f"execution_date={signal.execution_date or 'none'}"
            )
    differences = [abs(expected[item] - actual[item]) for item in expected.keys() & actual.keys()]
    mismatched = [
        signal_key(item)
        for item in sorted(expected.keys() & actual.keys())
        if abs(expected[item] - actual[item]) > WEIGHT_TOLERANCE
    ]
    missing_signals.extend(mismatched)
    maximum_difference = max(differences, default=Decimal("0"))
    status = (
        "passed"
        if not missing_signals
        and not unexpected_signals
        and not invalid_phase_signals
        and not duplicate_signals
        else "blocked"
    )
    return {
        "contract": SIGNAL_COMPARISON_CONTRACT,
        "status": status,
        "expected_signal_count": len(expected),
        "event_signal_count": len(event_run.target_weight_signals),
        "matched_signal_count": sum(
            1
            for item in expected.keys() & actual.keys()
            if abs(expected[item] - actual[item]) <= WEIGHT_TOLERANCE
        ),
        "maximum_absolute_weight_difference": decimal_string(maximum_difference),
        "missing_signals": sorted(set(missing_signals)),
        "unexpected_signals": unexpected_signals,
        "invalid_phase_signals": invalid_phase_signals,
        "duplicate_signals": duplicate_signals,
        "tolerance": decimal_string(WEIGHT_TOLERANCE),
        "disclosure": (
            "逐一比较纯函数在收盘决策日产生的非空目标权重与事件策略"
            " order_target_percent 调用，并要求下一交易日开盘执行。"
        ),
    }


def audit_target_weights_point_in_time(
    *,
    code: str,
    market: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    initial_cash: Decimal,
    parameters: dict[str, Any],
    snapshot: PythonResearchSnapshot,
    frames: dict[str, pd.DataFrame],
    calendar: list[date],
    full_weights: pd.DataFrame,
) -> dict[str, Any]:
    mismatch_dates: list[date] = []
    maximum_difference = Decimal("0")
    for index, audit_date in enumerate(calendar):
        prefix_calendar = calendar[: index + 1]
        prefix_frames = {symbol: frame.iloc[: index + 1].copy() for symbol, frame in frames.items()}
        prefix_weights, _ = evaluate_target_weights(
            code=code,
            market=market,
            symbols=symbols,
            start_date=start_date,
            end_date=audit_date,
            initial_cash=initial_cash,
            parameters=parameters,
            snapshot=snapshot,
            frames=prefix_frames,
            calendar=prefix_calendar,
        )
        prefix_row = prefix_weights.iloc[-1]
        full_row = full_weights.iloc[index]
        row_mismatch = False
        for symbol in symbols:
            prefix_value = prefix_row[symbol]
            full_value = full_row[symbol]
            if pd.isna(prefix_value) and pd.isna(full_value):
                continue
            if pd.isna(prefix_value) != pd.isna(full_value):
                row_mismatch = True
                maximum_difference = max(maximum_difference, Decimal("1"))
                continue
            difference = abs(Decimal(str(prefix_value)) - Decimal(str(full_value)))
            maximum_difference = max(maximum_difference, difference)
            if difference > WEIGHT_TOLERANCE:
                row_mismatch = True
        if row_mismatch:
            mismatch_dates.append(audit_date)
    return {
        "contract": POINT_IN_TIME_AUDIT_CONTRACT,
        "status": "passed" if not mismatch_dates else "blocked",
        "audited_date_count": len(calendar),
        "total_date_count": len(calendar),
        "maximum_absolute_difference": decimal_string(maximum_difference),
        "mismatch_dates": mismatch_dates,
        "tolerance": decimal_string(WEIGHT_TOLERANCE),
        "disclosure": (
            "对每个交易日重新执行独立策略命名空间与截断行情，仅比较该日前缀的"
            "当日输出和全样本当日输出；差异表示纯信号可能读取未来数据或依赖可变全局状态。"
        ),
    }


def build_contract_findings(
    *,
    point_in_time_audit: dict[str, Any],
    signal_comparison: dict[str, Any],
    order_replay: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if point_in_time_audit["status"] != "passed":
        findings.append(
            {
                "code": "point_in_time_audit_failed",
                "severity": "blocking",
                "message": "纯目标权重未通过逐日前缀一致性审计，存在前视或状态污染风险。",
            }
        )
    if signal_comparison["status"] != "passed":
        findings.append(
            {
                "code": "signal_contract_mismatch",
                "severity": "blocking",
                "message": "纯目标权重与事件策略的目标仓位决策不一致。",
            }
        )
    if order_replay["status"] != "passed":
        findings.append(
            {
                "code": "order_replay_failed",
                "severity": "blocking",
                "message": "事件引擎成交带未通过 vectorbt 组合记账重放。",
            }
        )
    if not findings:
        findings.append(
            {
                "code": "dual_path_contract_passed",
                "severity": "info",
                "message": "前视审计、目标权重对账和规范成交带重放均已通过。",
            }
        )
    findings.append(
        {
            "code": "exploratory_full_sample_only",
            "severity": "warning",
            "message": "本扫描使用全样本选参，只能用于探索；晋级仍需滚动样本外验证。",
        }
    )
    return findings


def serialize_target_weights(
    weights: pd.DataFrame,
) -> list[PythonVectorizedTargetWeightPointRead]:
    return [
        PythonVectorizedTargetWeightPointRead(
            signal_date=timestamp.date(),
            weights={
                symbol: (None if pd.isna(value) else Decimal(str(value)))
                for symbol, value in row.items()
            },
        )
        for timestamp, row in weights.iterrows()
        if row.notna().any()
    ]


def build_cost_model(context: PythonBacktestContext) -> dict[str, Any]:
    return {
        "fast_stage": {
            "commission_bps": decimal_string(context.commission_bps),
            "minimum_commission": "0",
            "slippage_bps": decimal_string(context.slippage_bps),
            "lot_size": "fractional",
            "status": "screening_approximation",
        },
        "exact_stage": {
            "commission_bps": decimal_string(context.commission_bps),
            "minimum_commission": decimal_string(context.min_commission),
            "slippage_bps": decimal_string(context.slippage_bps),
            "lot_size": 100,
            "status": "canonical",
        },
    }


def build_vector_benchmark_metrics(
    *,
    snapshot: PythonResearchSnapshot,
    benchmark_symbol: str,
    calendar: list[date],
    total_return: Decimal,
) -> dict[str, Any]:
    closes = {
        row.trade_date: row.close for row in snapshot.bars_by_symbol.get(benchmark_symbol, [])
    }
    observed = [closes[item] for item in calendar if item in closes]
    if len(observed) < 2 or observed[0] <= 0:
        return {
            "benchmark_symbol": benchmark_symbol,
            "benchmark_status": "missing",
            "benchmark_return": None,
            "excess_return": None,
        }
    benchmark_return = (observed[-1] - observed[0]) / observed[0]
    return {
        "benchmark_symbol": benchmark_symbol,
        "benchmark_status": "ready",
        "benchmark_return": decimal_string(benchmark_return),
        "excess_return": decimal_string(total_return - benchmark_return),
    }


def build_daily_returns(
    *,
    initial_cash: Decimal,
    equity_values: list[Decimal],
) -> list[float]:
    returns: list[float] = []
    previous = initial_cash
    for value in equity_values:
        returns.append(float((value - previous) / previous) if previous > 0 else 0.0)
        previous = value
    return returns


def annualize_return(
    *,
    initial_cash: Decimal,
    final_equity: Decimal,
    periods: int,
) -> float:
    if initial_cash <= 0 or final_equity <= 0 or periods <= 0:
        return 0.0
    return float((final_equity / initial_cash) ** (Decimal(TRADING_DAYS_PER_YEAR) / periods) - 1)


def calculate_max_drawdown(
    *,
    initial_cash: Decimal,
    equity_values: list[Decimal],
) -> Decimal:
    peak = initial_cash
    maximum = Decimal("0")
    for value in equity_values:
        peak = max(peak, value)
        if peak > 0:
            maximum = max(maximum, (peak - value) / peak)
    return maximum


def copy_market_frames(
    frames: dict[str, pd.DataFrame],
) -> dict[str, pd.DataFrame]:
    return {symbol: frame.copy(deep=True) for symbol, frame in frames.items()}


def parameter_key(parameters: dict[str, Any]) -> str:
    return repr(sorted(parameters.items()))


def signal_key(item: tuple[date, str]) -> str:
    return f"{item[0].isoformat()}|{item[1]}"


def decimal_string(value: Decimal) -> str:
    if value == 0:
        return "0"
    return format(value.normalize(), "f")
