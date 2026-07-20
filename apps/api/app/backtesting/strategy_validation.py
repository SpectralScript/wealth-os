from __future__ import annotations

import json
import math
import statistics
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, cast
from uuid import uuid4

from app.backtesting.contracts import VALIDATION_ENGINE_VERSION
from app.backtesting.engine_comparison import (
    aggregate_engine_comparisons,
    compare_event_run_with_vectorbt,
)
from app.backtesting.python_runner import (
    PythonBacktestResult,
    PythonResearchSnapshot,
    run_python_backtest_from_snapshot,
    run_python_parameter_scan_from_snapshot,
)
from app.schemas.backtest import (
    PythonBacktestDataDependencyRead,
    PythonEngineComparisonRead,
    PythonStrategyValidationFoldRead,
    PythonStrategyValidationRead,
)

VALIDATION_POLICY_VERSION = "personal-medium-low-frequency-validation-v2"
MAXIMUM_OOS_DRAWDOWN = Decimal("0.35")
MINIMUM_PARAMETER_STABILITY = Decimal("0.50")


def run_python_strategy_validation_from_snapshot(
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
    training_days: int,
    test_days: int,
    step_days: int,
    minimum_folds: int,
    anchored_training: bool,
    cost_multipliers: list[Decimal],
    snapshot: PythonResearchSnapshot,
) -> PythonStrategyValidationRead:
    trading_dates = sorted(
        {
            row.trade_date
            for symbol in symbols
            for row in snapshot.bars_by_symbol.get(symbol, [])
            if start_date <= row.trade_date <= end_date
        }
    )
    fold_windows = build_walk_forward_windows(
        trading_dates,
        training_days=training_days,
        test_days=test_days,
        step_days=step_days,
        anchored_training=anchored_training,
    )
    folds: list[dict[str, Any]] = []
    baseline_runs: list[PythonBacktestResult] = []
    stressed_runs: dict[Decimal, list[PythonBacktestResult]] = {
        multiplier: [] for multiplier in cost_multipliers
    }
    training_metrics: list[dict[str, Any]] = []
    selected_parameters: list[dict[str, Any]] = []
    engine_comparisons: list[dict[str, Any]] = []

    for fold_number, (training_start, training_end, test_start, test_end) in enumerate(
        fold_windows,
        start=1,
    ):
        scan = run_python_parameter_scan_from_snapshot(
            name=f"{name} · 训练窗口 {fold_number}",
            code=code,
            market=market,
            symbols=symbols,
            start_date=training_start,
            end_date=training_end,
            initial_cash=initial_cash,
            data_items=data_items,
            parameters=parameters,
            parameter_grid=parameter_grid,
            sort_metric=sort_metric,
            snapshot=snapshot,
        )
        if not scan.results:
            continue
        best_candidate = scan.results[0]
        fold_parameters = dict(best_candidate.parameters)
        selected_parameters.append(fold_parameters)
        training_metrics.append(dict(best_candidate.metrics))

        fold_stress_metrics: dict[str, dict[str, Any]] = {}
        baseline_run: PythonBacktestResult | None = None
        for multiplier in cost_multipliers:
            run = run_python_backtest_from_snapshot(
                name=f"{name} · 样本外窗口 {fold_number} · {cost_multiplier_key(multiplier)}",
                code=code,
                market=market,
                symbols=symbols,
                start_date=test_start,
                end_date=test_end,
                initial_cash=initial_cash,
                data_items=data_items,
                parameters=fold_parameters,
                snapshot=snapshot,
                cost_multiplier=multiplier,
            )
            stressed_runs[multiplier].append(run)
            fold_stress_metrics[cost_multiplier_key(multiplier)] = dict(run.metrics)
            if multiplier == Decimal("1"):
                baseline_run = run
        if baseline_run is None:
            raise ValueError("策略验证缺少 1 倍基准成本运行。")
        baseline_runs.append(baseline_run)
        engine_comparison = compare_event_run_with_vectorbt(
            event_run=baseline_run,
            snapshot=snapshot,
        )
        engine_comparisons.append(engine_comparison)
        folds.append(
            {
                "fold": fold_number,
                "training_start": training_start,
                "training_end": training_end,
                "test_start": test_start,
                "test_end": test_end,
                "selected_parameters": fold_parameters,
                "training_metrics": dict(best_candidate.metrics),
                "test_metrics": dict(baseline_run.metrics),
                "cost_stress_metrics": fold_stress_metrics,
                "engine_comparison": engine_comparison,
            }
        )

    aggregate_metrics = aggregate_oos_runs(baseline_runs)
    aggregate_metrics.update(aggregate_training_metrics(training_metrics))
    parameter_stability = build_parameter_stability(selected_parameters)
    engine_comparison = aggregate_engine_comparisons(engine_comparisons)
    engine_comparison_read = PythonEngineComparisonRead.model_validate(engine_comparison)
    cost_stress = [
        {
            "multiplier": str(multiplier),
            "label": cost_multiplier_key(multiplier),
            "metrics": aggregate_oos_runs(stressed_runs[multiplier]),
        }
        for multiplier in cost_multipliers
    ]
    findings = build_validation_findings(
        fold_count=len(folds),
        minimum_folds=minimum_folds,
        aggregate_metrics=aggregate_metrics,
        parameter_stability=parameter_stability,
        cost_stress=cost_stress,
        engine_comparison=engine_comparison,
    )
    acceptance_status = (
        "blocked" if any(finding["severity"] == "blocking" for finding in findings) else "ready"
    )
    return PythonStrategyValidationRead(
        id=str(uuid4()),
        name=name,
        status="completed",
        engine=VALIDATION_ENGINE_VERSION,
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
        training_days=training_days,
        test_days=test_days,
        step_days=step_days,
        minimum_folds=minimum_folds,
        anchored_training=anchored_training,
        cost_multipliers=cost_multipliers,
        fold_count=len(folds),
        aggregate_metrics=aggregate_metrics,
        cost_stress=cost_stress,
        parameter_stability=parameter_stability,
        engine_comparison=engine_comparison_read,
        acceptance_status=acceptance_status,
        findings=findings,
        folds=[PythonStrategyValidationFoldRead.model_validate(item) for item in folds],
        summary=(
            f"滚动验证完成：{len(folds)} 个样本外窗口，"
            f"验收状态为{'通过' if acceptance_status == 'ready' else '阻断'}。"
        ),
    )


def build_walk_forward_windows(
    trading_dates: list[date],
    *,
    training_days: int,
    test_days: int,
    step_days: int,
    anchored_training: bool,
) -> list[tuple[date, date, date, date]]:
    windows: list[tuple[date, date, date, date]] = []
    test_start_index = training_days
    while test_start_index + test_days <= len(trading_dates):
        training_start_index = 0 if anchored_training else test_start_index - training_days
        windows.append(
            (
                trading_dates[training_start_index],
                trading_dates[test_start_index - 1],
                trading_dates[test_start_index],
                trading_dates[test_start_index + test_days - 1],
            )
        )
        test_start_index += step_days
    return windows


def aggregate_oos_runs(runs: list[PythonBacktestResult]) -> dict[str, Any]:
    if not runs:
        return {
            "observation_count": 0,
            "fold_count": 0,
            "trade_count": 0,
            "total_return": "0",
            "annualized_return": 0.0,
            "annualized_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "max_drawdown": "0",
            "total_commission": "0",
            "average_daily_turnover": 0.0,
            "benchmark_status": "missing",
            "benchmark_return": None,
            "excess_return": None,
            "cost_model_status": "missing",
        }

    daily_returns = [float(point.daily_return) for run in runs for point in run.equity]
    compounded_growth = math.prod(1 + value for value in daily_returns)
    total_return = compounded_growth - 1
    annualized_return = (
        compounded_growth ** (252 / len(daily_returns)) - 1
        if daily_returns and compounded_growth > 0
        else 0.0
    )
    annualized_volatility = (
        statistics.stdev(daily_returns) * math.sqrt(252) if len(daily_returns) >= 2 else 0.0
    )
    sharpe_ratio = (
        statistics.mean(daily_returns) * math.sqrt(252) / annualized_volatility
        if annualized_volatility > 0
        else 0.0
    )
    turnover_numerator = sum(
        decimal_metric(run.metrics, "average_daily_turnover") * len(run.equity) for run in runs
    )
    total_commission = sum(
        (decimal_metric(run.metrics, "total_commission") for run in runs),
        Decimal("0"),
    )
    benchmark_symbols = {
        str(run.metrics["benchmark_symbol"]) for run in runs if run.metrics.get("benchmark_symbol")
    }
    benchmark_ready = len(benchmark_symbols) == 1 and all(
        int(run.metrics.get("benchmark_observation_count", 0)) >= len(run.equity) for run in runs
    )
    benchmark_return = (
        math.prod(1 + float(decimal_metric(run.metrics, "benchmark_return")) for run in runs) - 1
        if benchmark_ready
        else None
    )
    cost_model_ready = any(
        decimal_metric(run.metrics, "commission_bps") > 0
        or decimal_metric(run.metrics, "minimum_commission") > 0
        or decimal_metric(run.metrics, "slippage_bps") > 0
        for run in runs
    )
    return {
        "observation_count": len(daily_returns),
        "fold_count": len(runs),
        "trade_count": sum(len(run.trades) for run in runs),
        "total_return": decimal_string(total_return),
        "annualized_return": round(annualized_return, 8),
        "annualized_volatility": round(annualized_volatility, 8),
        "sharpe_ratio": round(sharpe_ratio, 8),
        "max_drawdown": decimal_string(maximum_drawdown(daily_returns)),
        "total_commission": decimal_string(total_commission),
        "average_daily_turnover": (
            round(float(turnover_numerator / len(daily_returns)), 8) if daily_returns else 0.0
        ),
        "benchmark_status": "ready" if benchmark_ready else "missing",
        "benchmark_symbol": next(iter(benchmark_symbols)) if benchmark_ready else None,
        "benchmark_return": (
            decimal_string(benchmark_return) if benchmark_return is not None else None
        ),
        "excess_return": (
            decimal_string(total_return - benchmark_return)
            if benchmark_return is not None
            else None
        ),
        "cost_model_status": "ready" if cost_model_ready else "missing",
    }


def aggregate_training_metrics(metrics: list[dict[str, Any]]) -> dict[str, Any]:
    if not metrics:
        return {
            "mean_training_total_return": "0",
            "mean_training_sharpe_ratio": 0.0,
        }
    return {
        "mean_training_total_return": decimal_string(
            sum(
                (decimal_metric(item, "total_return") for item in metrics),
                Decimal("0"),
            )
            / len(metrics)
        ),
        "mean_training_sharpe_ratio": round(
            sum(float(decimal_metric(item, "sharpe_ratio")) for item in metrics) / len(metrics),
            8,
        ),
    }


def build_parameter_stability(
    selected_parameters: list[dict[str, Any]],
) -> dict[str, Any]:
    parameter_names = sorted({name for parameters in selected_parameters for name in parameters})
    details: list[dict[str, Any]] = []
    scores: list[Decimal] = []
    for name in parameter_names:
        encoded_values = [
            json.dumps(
                parameters.get(name),
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
            for parameters in selected_parameters
        ]
        counts = {value: encoded_values.count(value) for value in sorted(set(encoded_values))}
        mode_value, mode_count = max(
            counts.items(),
            key=lambda item: (item[1], item[0]),
            default=("null", 0),
        )
        score = (
            Decimal(mode_count) / Decimal(len(encoded_values)) if encoded_values else Decimal("0")
        )
        scores.append(score)
        details.append(
            {
                "parameter": name,
                "selected_values": [json.loads(value) for value in encoded_values],
                "mode": json.loads(mode_value),
                "mode_share": decimal_string(score),
                "unique_count": len(counts),
            }
        )
    overall_score = sum(scores, Decimal("0")) / len(scores) if scores else Decimal("0")
    return {
        "model_version": "fold-selection-mode-share-v1",
        "score": decimal_string(overall_score),
        "fold_count": len(selected_parameters),
        "parameters": details,
    }


def build_validation_findings(
    *,
    fold_count: int,
    minimum_folds: int,
    aggregate_metrics: dict[str, Any],
    parameter_stability: dict[str, Any],
    cost_stress: list[dict[str, Any]],
    engine_comparison: dict[str, Any],
) -> list[dict[str, Any]]:
    highest_cost = max(
        cost_stress,
        key=lambda item: Decimal(str(item["multiplier"])),
        default={"multiplier": "0", "metrics": {"total_return": "0"}},
    )
    highest_cost_metrics = cast(dict[str, Any], highest_cost["metrics"])
    checks = [
        (
            "minimum_oos_folds",
            fold_count >= minimum_folds,
            fold_count,
            minimum_folds,
            f"样本外窗口少于 {minimum_folds} 个，无法形成稳定的滚动验证证据。",
        ),
        (
            "oos_trade_count",
            int(aggregate_metrics["trade_count"]) >= minimum_folds,
            int(aggregate_metrics["trade_count"]),
            minimum_folds,
            "样本外交易次数不足，无法验证执行和成本影响。",
        ),
        (
            "oos_positive_return",
            decimal_metric(aggregate_metrics, "total_return") > 0,
            aggregate_metrics["total_return"],
            "> 0",
            "样本外组合收益不为正，策略不能晋级。",
        ),
        (
            "oos_benchmark_ready",
            aggregate_metrics["benchmark_status"] == "ready",
            aggregate_metrics["benchmark_status"],
            "ready",
            "样本外区间缺少完整正式基准；策略代码应使用 set_benchmark()。",
        ),
        (
            "oos_positive_excess_return",
            aggregate_metrics["excess_return"] is not None
            and decimal_metric(aggregate_metrics, "excess_return") > 0,
            aggregate_metrics["excess_return"],
            "> 0",
            "样本外超额收益不为正，策略不能晋级。",
        ),
        (
            "oos_maximum_drawdown",
            decimal_metric(aggregate_metrics, "max_drawdown") <= MAXIMUM_OOS_DRAWDOWN,
            aggregate_metrics["max_drawdown"],
            str(MAXIMUM_OOS_DRAWDOWN),
            "样本外最大回撤超过个人中低频策略默认上限 35%。",
        ),
        (
            "parameter_stability",
            decimal_metric(parameter_stability, "score") >= MINIMUM_PARAMETER_STABILITY,
            parameter_stability["score"],
            str(MINIMUM_PARAMETER_STABILITY),
            "滚动窗口选择的参数不稳定，主参数众数占比不足 50%。",
        ),
        (
            "cost_model_configured",
            aggregate_metrics["cost_model_status"] == "ready",
            aggregate_metrics["cost_model_status"],
            "ready",
            "策略没有配置佣金或滑点，成本压力测试没有真实含义。",
        ),
        (
            "highest_cost_positive_return",
            decimal_metric(highest_cost_metrics, "total_return") > 0,
            highest_cost_metrics["total_return"],
            "> 0",
            f"{highest_cost['multiplier']} 倍成本下样本外收益不为正。",
        ),
        (
            "dual_engine_consistency",
            engine_comparison["status"] == "passed",
            engine_comparison["status"],
            "passed",
            (
                "vectorbt 与事件引擎的组合记账重放未通过一致性容差，"
                "或存在当前重放契约不支持的成交形态。"
            ),
        ),
    ]
    return [
        {
            "rule_code": rule_code,
            "category": "strategy_validation",
            "severity": "info" if passed else "blocking",
            "status": "passed" if passed else "blocked",
            "actual": actual,
            "threshold": threshold,
            "message": "策略验收规则通过。" if passed else message,
            "policy_version": VALIDATION_POLICY_VERSION,
        }
        for rule_code, passed, actual, threshold, message in checks
    ]


def maximum_drawdown(daily_returns: list[float]) -> float:
    equity = 1.0
    peak = 1.0
    drawdown = 0.0
    for daily_return in daily_returns:
        equity *= 1 + daily_return
        peak = max(peak, equity)
        if peak > 0:
            drawdown = max(drawdown, (peak - equity) / peak)
    return drawdown


def cost_multiplier_key(multiplier: Decimal) -> str:
    return f"{multiplier.normalize()}x"


def decimal_metric(metrics: dict[str, Any], key: str) -> Decimal:
    try:
        value = Decimal(str(metrics.get(key, 0)))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("Infinity")
    return value if value.is_finite() else Decimal("Infinity")


def decimal_string(value: Decimal | float) -> str:
    parsed = Decimal(str(value))
    if not parsed.is_finite():
        return "0"
    return format(parsed.quantize(Decimal("0.00000001")), "f")
