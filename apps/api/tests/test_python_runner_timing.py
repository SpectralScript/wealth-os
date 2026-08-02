from datetime import date
from decimal import Decimal

from app.backtesting.python_runner import (
    PythonDailyBar,
    PythonDataDependency,
    PythonResearchSnapshot,
    run_python_backtest_from_snapshot,
)


def build_timing_snapshot() -> PythonResearchSnapshot:
    return PythonResearchSnapshot(
        bars_by_symbol={
            "600000.SS": [
                PythonDailyBar(
                    trade_date=date(2026, 5, 11),
                    open=Decimal("10"),
                    high=Decimal("22"),
                    low=Decimal("9"),
                    close=Decimal("20"),
                    volume=1000,
                    amount=Decimal("20000"),
                ),
                PythonDailyBar(
                    trade_date=date(2026, 5, 12),
                    open=Decimal("11"),
                    high=Decimal("23"),
                    low=Decimal("10"),
                    close=Decimal("21"),
                    volume=1100,
                    amount=Decimal("23100"),
                ),
                PythonDailyBar(
                    trade_date=date(2026, 5, 13),
                    open=Decimal("12"),
                    high=Decimal("24"),
                    low=Decimal("11"),
                    close=Decimal("22"),
                    volume=1200,
                    amount=Decimal("26400"),
                ),
            ]
        },
        instrument_ids_by_symbol={"600000.SS": "instrument-600000"},
        data_dependencies=[
            PythonDataDependency(
                data_item_code="cn_a_daily_bars",
                status="ready",
                record_count=3,
                latest_observed_at="2026-05-13",
                coverage={"by_symbol": {"600000.SS": 3}},
                message="测试行情已就绪。",
            )
        ],
    )


def run_timing_strategy(code: str):
    return run_python_backtest_from_snapshot(
        name="日线时序验证",
        code=code,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2026, 5, 11),
        end_date=date(2026, 5, 13),
        initial_cash=Decimal("10000"),
        data_items=["cn_a_daily_bars"],
        snapshot=build_timing_snapshot(),
    )


def test_handle_data_cannot_read_same_day_close_and_trades_at_open() -> None:
    result = run_timing_strategy(
        "\n".join(
            [
                "from wealthquant import get_current_data, history, order_target, record",
                "",
                "def handle_data(context, data):",
                "    current = get_current_data()['600000.SS']",
                "    record(",
                "        visible_close=float(current.close),",
                "        close_history=history('600000.SS', 10, 'close'),",
                "    )",
                "    if str(context.current_date) == '2026-05-11':",
                "        order_target('600000.SS', 100, reason='open_entry')",
            ]
        )
    )

    assert [record.values["visible_close"] for record in result.records] == [10.0, 11.0, 12.0]
    assert [record.values["close_history"] for record in result.records] == [
        [],
        [20.0],
        [20.0, 21.0],
    ]
    assert result.trades[0].trade_date == date(2026, 5, 11)
    assert result.trades[0].price == Decimal("10.0000")


def test_strategy_can_emit_versionable_factor_exposure_records() -> None:
    result = run_timing_strategy(
        "\n".join(
            [
                "from wealthquant import record_factor",
                "",
                "def handle_data(context, data):",
                "    record_factor(",
                "        '600000.SS',",
                "        'quality_zscore',",
                "        0.75,",
                "        name='质量 Z 分数',",
                "        formula='zscore(roe - debt_to_assets)',",
                "        observation_count=252,",
                "    )",
            ]
        )
    )

    values = result.records[-1].values
    assert values["record_type"] == "factor_exposure"
    assert values["instrument_id"] == "instrument-600000"
    assert values["factor_code"] == "quality_zscore"
    assert values["normalization"] == "zscore"


def test_strategy_standard_data_reads_preloaded_rows_without_http() -> None:
    result = run_timing_strategy(
        "\n".join(
            [
                "from wealthquant import record, standard_data",
                "",
                "def handle_data(context, data):",
                "    rows = standard_data.read(",
                "        'cn_a_daily_bars',",
                "        object_ids=('600000.SS',),",
                "        count=2,",
                "        fields=('trade_date', 'close'),",
                "    )",
                "    record(standard_rows=rows)",
            ]
        )
    )

    assert result.records[0].values["standard_rows"] == []
    assert result.records[1].values["standard_rows"] == [
        {"trade_date": "2026-05-11", "close": "20"}
    ]
    assert result.records[2].values["standard_rows"] == [
        {"trade_date": "2026-05-11", "close": "20"},
        {"trade_date": "2026-05-12", "close": "21"},
    ]


def test_close_signal_is_filled_at_next_session_open() -> None:
    result = run_timing_strategy(
        "\n".join(
            [
                "from wealthquant import history, order_target, record, run_daily",
                "",
                "def initialize(context):",
                "    run_daily(close_signal, time='close')",
                "",
                "def close_signal(context):",
                "    record(close_history=history('600000.SS', 10, 'close'))",
                "    if str(context.current_date) == '2026-05-11':",
                "        order_target('600000.SS', 100, reason='next_open_entry')",
                "",
                "def handle_data(context, data):",
                "    pass",
            ]
        )
    )

    assert result.records[0].values["close_history"] == [20.0]
    assert len(result.trades) == 1
    assert result.trades[0].trade_date == date(2026, 5, 12)
    assert result.trades[0].price == Decimal("11.0000")
    assert len(result.target_weight_signals) == 0


def test_close_target_weight_signal_records_next_session_execution() -> None:
    result = run_timing_strategy(
        "\n".join(
            [
                "from wealthquant import order_target_percent, run_daily",
                "",
                "def initialize(context):",
                "    run_daily(close_signal, time='close')",
                "",
                "def close_signal(context):",
                "    if str(context.current_date) == '2026-05-11':",
                "        order_target_percent(",
                "            '600000.SS', 0.5, reason='target_weight_entry'",
                "        )",
                "",
                "def handle_data(context, data):",
                "    pass",
            ]
        )
    )

    assert len(result.target_weight_signals) == 1
    signal = result.target_weight_signals[0]
    assert signal.decision_date == date(2026, 5, 11)
    assert signal.execution_date == date(2026, 5, 12)
    assert signal.target_weight == Decimal("0.5")
    assert signal.phase == "close"
    assert result.trades[0].trade_date == date(2026, 5, 12)


def test_before_trading_start_order_is_filled_at_same_session_open() -> None:
    result = run_timing_strategy(
        "\n".join(
            [
                "from wealthquant import order_target",
                "",
                "def before_trading_start(context):",
                "    if str(context.current_date) == '2026-05-11':",
                "        order_target('600000.SS', 100, reason='preopen_entry')",
                "",
                "def handle_data(context, data):",
                "    pass",
            ]
        )
    )

    assert len(result.trades) == 1
    assert result.trades[0].trade_date == date(2026, 5, 11)
    assert result.trades[0].price == Decimal("10.0000")
