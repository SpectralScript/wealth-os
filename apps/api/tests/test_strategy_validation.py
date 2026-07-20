from datetime import date, timedelta
from decimal import Decimal

from app.backtesting.engine_comparison import compare_event_run_with_vectorbt
from app.backtesting.python_runner import (
    PythonBacktestResult,
    PythonDailyBar,
    PythonDataDependency,
    PythonEquityPoint,
    PythonResearchSnapshot,
    PythonTrade,
)
from app.backtesting.strategy_validation import (
    build_walk_forward_windows,
    run_python_strategy_validation_from_snapshot,
)
from app.jobs.types import JobType
from app.models import JobRun
from app.services.research_quality import evaluate_research_quality
from app.services.research_runs import extract_result_metadata

STRATEGY_CODE = """
from wealthquant import (
    order_target_percent,
    parameter,
    set_benchmark,
    set_commission,
    set_slippage,
)

def initialize(context):
    set_benchmark("000300.SH")
    set_commission(commission_bps=5, min_fee=5)
    set_slippage(slippage_bps=5)

def handle_data(context, data):
    order_target_percent(
        "600000.SS",
        parameter("target_weight", 1),
        reason="walk_forward_target",
    )
"""


def research_snapshot(observation_count: int = 120) -> PythonResearchSnapshot:
    start = date(2025, 1, 1)
    stock_rows: list[PythonDailyBar] = []
    benchmark_rows: list[PythonDailyBar] = []
    stock_price = Decimal("10")
    benchmark_price = Decimal("10")
    for index in range(observation_count):
        trade_date = start + timedelta(days=index)
        stock_price *= Decimal("1.003")
        benchmark_price *= Decimal("1.001")
        stock_rows.append(
            daily_bar(
                trade_date,
                stock_price,
                instrument_id="stock-1",
                amount=Decimal("10000000"),
            )
        )
        benchmark_rows.append(
            daily_bar(
                trade_date,
                benchmark_price,
                instrument_id="benchmark-1",
                amount=Decimal("50000000"),
            )
        )
    return PythonResearchSnapshot(
        bars_by_symbol={
            "600000.SS": stock_rows,
            "000300.SH": benchmark_rows,
        },
        instrument_ids_by_symbol={
            "600000.SS": "stock-1",
            "000300.SH": "benchmark-1",
        },
        data_item_records={},
        data_dependencies=[
            PythonDataDependency(
                data_item_code="cn_a_daily_bars",
                status="ready",
                record_count=observation_count,
                latest_observed_at=stock_rows[-1].trade_date.isoformat(),
                coverage={"by_symbol": {"600000.SS": observation_count}},
                message="行情数据已就绪。",
            )
        ],
    )


def daily_bar(
    trade_date: date,
    price: Decimal,
    *,
    instrument_id: str,
    amount: Decimal,
) -> PythonDailyBar:
    return PythonDailyBar(
        instrument_id=instrument_id,
        trade_date=trade_date,
        open=price,
        high=price,
        low=price,
        close=price,
        volume=1_000_000,
        amount=amount,
    )


def test_walk_forward_windows_keep_training_and_test_periods_separate() -> None:
    dates = [date(2025, 1, 1) + timedelta(days=index) for index in range(120)]

    windows = build_walk_forward_windows(
        dates,
        training_days=60,
        test_days=20,
        step_days=20,
        anchored_training=False,
    )

    assert len(windows) == 3
    assert windows[0] == (
        date(2025, 1, 1),
        date(2025, 3, 1),
        date(2025, 3, 2),
        date(2025, 3, 21),
    )
    assert all(training_end < test_start for _, training_end, test_start, _ in windows)


def test_strategy_validation_runs_oos_folds_and_cost_stress() -> None:
    snapshot = research_snapshot()

    validation = run_python_strategy_validation_from_snapshot(
        name="滚动验收测试",
        code=STRATEGY_CODE,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2025, 1, 1),
        end_date=date(2025, 4, 30),
        initial_cash=Decimal("100000"),
        data_items=["cn_a_daily_bars"],
        parameters={},
        parameter_grid={"target_weight": [Decimal("0.5"), Decimal("1")]},
        sort_metric="total_return",
        training_days=60,
        test_days=20,
        step_days=20,
        minimum_folds=3,
        anchored_training=False,
        cost_multipliers=[
            Decimal("1"),
            Decimal("1.5"),
            Decimal("2"),
        ],
        snapshot=snapshot,
    )

    assert validation.engine == "wealthquant-walk-forward-validation-v2"
    assert validation.fold_count == 3
    assert validation.acceptance_status == "ready"
    assert validation.aggregate_metrics["observation_count"] == 60
    assert validation.aggregate_metrics["benchmark_status"] == "ready"
    assert Decimal(str(validation.aggregate_metrics["excess_return"])) > 0
    assert validation.parameter_stability["score"] == "1.00000000"
    assert validation.engine_comparison.status == "passed"
    assert validation.engine_comparison.contract == "wealthquant-engine-comparison-v1"
    assert validation.engine_comparison.candidate_engine == "vectorbt-order-replay-v1"
    assert validation.engine_comparison.candidate_version == "1.1.0"
    assert validation.engine_comparison.compared_fold_count == 3
    assert validation.engine_comparison.event_trade_count == 3
    assert validation.engine_comparison.candidate_order_count == 3
    assert (
        Decimal(
            str(
                validation.engine_comparison.maximum_differences[
                    "total_return_bps"
                ]
            )
        )
        <= Decimal("1")
    )
    assert [item["label"] for item in validation.cost_stress] == [
        "1x",
        "1.5x",
        "2x",
    ]
    assert all(
        fold.training_end < fold.test_start
        and len(fold.cost_stress_metrics) == 3
        and int(fold.test_metrics["trade_count"]) > 0
        for fold in validation.folds
    )
    assert all(finding["status"] == "passed" for finding in validation.findings)

    gate = evaluate_research_quality(
        JobRun(job_type=JobType.PYTHON_STRATEGY_VALIDATION.value),
        validation.model_dump(mode="json"),
    )
    assert gate.status == "ready"
    assert gate.policy_version == "personal-medium-low-frequency-validation-v2"
    assert gate.policy_snapshot["portfolio_reset_each_fold"] is True
    metadata = extract_result_metadata(
        JobRun(job_type=JobType.PYTHON_STRATEGY_VALIDATION.value),
        validation.model_dump(mode="json"),
    )
    assert metadata["engine_dependencies"] == {"vectorbt": "1.1.0"}


def test_strategy_validation_blocks_when_history_cannot_form_required_folds() -> None:
    snapshot = research_snapshot(observation_count=100)

    validation = run_python_strategy_validation_from_snapshot(
        name="历史不足验收",
        code=STRATEGY_CODE,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2025, 1, 1),
        end_date=date(2025, 4, 10),
        initial_cash=Decimal("100000"),
        data_items=["cn_a_daily_bars"],
        parameters={},
        parameter_grid={"target_weight": [Decimal("1")]},
        sort_metric="total_return",
        training_days=60,
        test_days=20,
        step_days=20,
        minimum_folds=3,
        anchored_training=False,
        cost_multipliers=[Decimal("1"), Decimal("1.5"), Decimal("2")],
        snapshot=snapshot,
    )

    assert validation.fold_count == 2
    assert validation.acceptance_status == "blocked"
    minimum_folds = next(
        finding
        for finding in validation.findings
        if finding["rule_code"] == "minimum_oos_folds"
    )
    assert minimum_folds["status"] == "blocked"


def test_strategy_validation_blocks_unsupported_multi_fill_replay() -> None:
    code = STRATEGY_CODE.replace(
        'order_target_percent(\n        "600000.SS",',
        'order_target_percent("600000.SS", 0.5, reason="first_fill")\n'
        '    order_target_percent(\n        "600000.SS",',
    )

    validation = run_python_strategy_validation_from_snapshot(
        name="同日多成交验收",
        code=code,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2025, 1, 1),
        end_date=date(2025, 4, 30),
        initial_cash=Decimal("100000"),
        data_items=["cn_a_daily_bars"],
        parameters={},
        parameter_grid={"target_weight": [Decimal("1")]},
        sort_metric="total_return",
        training_days=60,
        test_days=20,
        step_days=20,
        minimum_folds=3,
        anchored_training=False,
        cost_multipliers=[Decimal("1"), Decimal("1.5"), Decimal("2")],
        snapshot=research_snapshot(),
    )

    assert validation.acceptance_status == "blocked"
    assert validation.engine_comparison.status == "blocked"
    assert validation.engine_comparison.compared_fold_count == 0
    assert any(
        "同一交易日同一证券存在多笔成交" in reason
        for reason in validation.engine_comparison.unsupported_reasons
    )
    dual_engine = next(
        finding
        for finding in validation.findings
        if finding["rule_code"] == "dual_engine_consistency"
    )
    assert dual_engine["status"] == "blocked"


def test_vectorbt_replay_blocks_missing_daily_valuation_instead_of_failing_job() -> None:
    first_date = date(2025, 1, 1)
    second_date = date(2025, 1, 2)
    event_run = PythonBacktestResult(
        id="event-run",
        name="缺少估值点",
        status="succeeded",
        engine="python_research_v1",
        market="CN",
        symbols=["600000.SS"],
        start_date=first_date,
        end_date=second_date,
        initial_cash=Decimal("1000"),
        final_cash=Decimal("900"),
        final_equity=Decimal("1010"),
        parameters={},
        data_items=["cn_a_daily_bars"],
        data_dependencies=[],
        metrics={},
        summary="",
        equity=[
            PythonEquityPoint(
                trade_date=first_date,
                cash=Decimal("900"),
                market_value=Decimal("100"),
                total_equity=Decimal("1000"),
                daily_return=Decimal("0"),
                positions={"600000.SS": 10},
            ),
            PythonEquityPoint(
                trade_date=second_date,
                cash=Decimal("900"),
                market_value=Decimal("110"),
                total_equity=Decimal("1010"),
                daily_return=Decimal("0.01"),
                positions={"600000.SS": 10},
            ),
        ],
        trades=[
            PythonTrade(
                trade_date=first_date,
                market="CN",
                symbol="600000.SS",
                side="buy",
                price=Decimal("10"),
                quantity=10,
                gross_amount=Decimal("100"),
                commission=Decimal("0"),
                slippage_bps=Decimal("0"),
                reason="test",
            )
        ],
        records=[],
    )
    snapshot = PythonResearchSnapshot(
        bars_by_symbol={
            "600000.SS": [
                daily_bar(
                    first_date,
                    Decimal("10"),
                    instrument_id="stock-1",
                    amount=Decimal("10000000"),
                )
            ]
        },
        instrument_ids_by_symbol={"600000.SS": "stock-1"},
        data_item_records={},
        data_dependencies=[],
    )

    comparison = compare_event_run_with_vectorbt(
        event_run=event_run,
        snapshot=snapshot,
    )

    assert comparison["status"] == "unsupported"
    assert comparison["candidate_order_count"] == 0
    assert comparison["unsupported_reasons"] == [
        "vectorbt 重放缺少 600000.SS 的 1 个收盘估值点。"
    ]
