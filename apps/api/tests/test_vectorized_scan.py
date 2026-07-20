from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.backtesting.python_runner import (
    PythonDailyBar,
    PythonDataDependency,
    PythonResearchSnapshot,
)
from app.backtesting.vectorized_scan import (
    run_python_vectorized_parameter_scan_from_snapshot,
)
from app.jobs.types import JobType
from app.models import JobRun
from app.services.research_quality import evaluate_research_quality


def build_vectorized_snapshot() -> PythonResearchSnapshot:
    start = date(2026, 5, 11)
    bars = [
        PythonDailyBar(
            trade_date=start + timedelta(days=index),
            open=Decimal(str(10 + index)),
            high=Decimal(str(11 + index)),
            low=Decimal(str(9 + index)),
            close=Decimal(str(10.5 + index)),
            volume=10000,
            amount=Decimal("100000"),
        )
        for index in range(4)
    ]
    return PythonResearchSnapshot(
        bars_by_symbol={"600000.SS": bars},
        data_item_records={},
        data_dependencies=[
            PythonDataDependency(
                data_item_code="cn_a_daily_bars",
                status="ready",
                record_count=4,
                latest_observed_at="2026-05-14",
                coverage={"by_symbol": {"600000.SS": 4}},
                message="测试行情已就绪。",
            )
        ],
    )


DUAL_PATH_STRATEGY = """
import pandas as pd
from wealthquant import (
    history,
    order_target_percent,
    run_daily,
    set_commission,
    set_slippage,
)

SYMBOL = "600000.SS"

def initialize(context):
    set_commission(commission_bps=3, min_fee=1)
    set_slippage(slippage_bps=1)
    run_daily(rebalance, time="close")

def rebalance(context):
    observation_count = len(history(SYMBOL, 99, "close"))
    if observation_count == 1:
        order_target_percent(SYMBOL, 0.5, reason="dual_path_entry")
    elif observation_count == 3:
        order_target_percent(SYMBOL, 0.0, reason="dual_path_exit")

def handle_data(context, data):
    pass

def build_target_weights(data, parameters):
    close = data[SYMBOL]["close"]
    weights = pd.DataFrame(index=close.index, columns=[SYMBOL], dtype=float)
    if len(close) >= 1:
        weights.iloc[0, 0] = 0.5
    if len(close) >= 3:
        weights.iloc[2, 0] = 0.0
    return weights
"""


def run_scan(code: str = DUAL_PATH_STRATEGY):
    return run_python_vectorized_parameter_scan_from_snapshot(
        name="双路径扫描验证",
        code=code,
        market="CN",
        symbols=["600000.SS"],
        start_date=date(2026, 5, 11),
        end_date=date(2026, 5, 14),
        initial_cash=Decimal("10000"),
        data_items=["cn_a_daily_bars"],
        parameters={},
        parameter_grid={"lookback": [10, 20]},
        sort_metric="total_return",
        shortlist_size=2,
        snapshot=build_vectorized_snapshot(),
    )


def test_vectorized_scan_screens_then_exactly_reranks_dual_path_strategy() -> None:
    result = run_scan()

    assert result.status == "completed"
    assert result.contract_status == "passed"
    assert result.candidate_count == 2
    assert result.exact_candidate_count == 2
    assert result.point_in_time_audit.status == "passed"
    assert result.point_in_time_audit.audited_date_count == 4
    assert result.signal_comparison.status == "passed"
    assert result.signal_comparison.expected_signal_count == 2
    assert result.order_replay.status == "passed"
    assert result.promotion_eligible is False
    assert len(result.selected_target_weights) == 2
    assert all(candidate.event_run is not None for candidate in result.results)
    assert result.cost_model["fast_stage"]["status"] == "screening_approximation"
    assert result.cost_model["exact_stage"]["lot_size"] == 100


def test_vectorized_scan_blocks_full_sample_future_leakage() -> None:
    result = run_scan(
        DUAL_PATH_STRATEGY.replace(
            "weights.iloc[0, 0] = 0.5",
            "weights.iloc[0, 0] = 0.5 if close.iloc[-1] > 12 else 0.0",
        )
    )

    assert result.contract_status == "blocked"
    assert result.point_in_time_audit.status == "blocked"
    assert result.point_in_time_audit.mismatch_dates == [date(2026, 5, 11)]


def test_vectorized_scan_requires_explicit_pure_target_weight_function() -> None:
    with pytest.raises(ValueError, match="build_target_weights"):
        run_scan(
            """
def handle_data(context, data):
    pass
"""
        )


def test_vectorized_scan_quality_gate_requires_review_not_promotion() -> None:
    result = run_scan()
    gate = evaluate_research_quality(
        JobRun(job_type=JobType.PYTHON_VECTORIZED_SCAN.value),
        result.model_dump(mode="json"),
    )

    assert gate.status == "review"
    assert gate.policy_version == "personal-medium-low-frequency-vectorized-scan-v1"
    assert gate.policy_snapshot["required_follow_up"] == (
        "walk_forward_out_of_sample_validation"
    )
    assert gate.policy_snapshot["rules"]["promotion_eligible"] is False
