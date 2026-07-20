from datetime import date, timedelta

from app.jobs.types import JobType
from app.models import JobRun
from app.services.research_quality import evaluate_research_quality


def backtest_result(
    *,
    observation_count: int = 252,
    trade_count: int = 1,
    dependency_status: str = "ready",
    max_drawdown: str = "0.10",
    average_daily_turnover: str = "0.10",
) -> dict[str, object]:
    start_date = date(2025, 1, 1)
    equity = [
        {
            "trade_date": start_date + timedelta(days=index),
            "cash": "50000",
            "market_value": "50000",
            "total_equity": "100000",
            "daily_return": "0",
            "positions": {},
        }
        for index in range(observation_count)
    ]
    trades = [
        {
            "trade_date": start_date,
            "market": "CN",
            "symbol": "600000.SS",
            "side": "buy",
            "price": "10",
            "quantity": 100,
            "gross_amount": "1000",
            "commission": "5",
            "slippage_bps": "5",
            "reason": "test_signal",
        }
        for _ in range(trade_count)
    ]
    return {
        "id": "quality-test-run",
        "name": "质量策略测试",
        "status": "completed",
        "engine": "python_research_v1",
        "market": "CN",
        "symbols": ["600000.SS"],
        "start_date": start_date,
        "end_date": start_date + timedelta(days=max(observation_count - 1, 0)),
        "initial_cash": "100000",
        "final_cash": "50000",
        "final_equity": "100000",
        "parameters": {},
        "data_items": ["cn_a_daily_bars"],
        "data_dependencies": [
            {
                "data_item_code": "cn_a_daily_bars",
                "status": dependency_status,
                "record_count": observation_count,
                "latest_observed_at": "2025-12-31",
                "coverage": {},
                "message": "行情数据已就绪。",
            }
        ],
        "metrics": {
            "trade_count": trade_count,
            "max_drawdown": max_drawdown,
            "average_daily_turnover": average_daily_turnover,
        },
        "summary": "质量策略测试完成。",
        "equity": equity,
        "trades": trades,
        "records": [],
    }


def research_job() -> JobRun:
    return JobRun(job_type=JobType.PYTHON_BACKTEST.value)


def test_quality_policy_marks_sufficient_run_ready() -> None:
    gate = evaluate_research_quality(research_job(), backtest_result())

    assert gate.status == "ready"
    assert gate.policy_version == "personal-medium-low-frequency-v1"
    assert all(
        finding["severity"] == "info"
        for finding in gate.findings
    )


def test_quality_policy_requires_review_for_short_or_high_risk_run() -> None:
    gate = evaluate_research_quality(
        research_job(),
        backtest_result(
            observation_count=100,
            max_drawdown="0.40",
            average_daily_turnover="0.60",
        ),
    )

    assert gate.status == "review"
    assert {
        finding["rule_code"]
        for finding in gate.findings
        if finding["severity"] == "warning"
    } == {
        "minimum_observations",
        "maximum_drawdown",
        "maximum_average_daily_turnover",
    }


def test_quality_policy_blocks_missing_data_and_zero_trades() -> None:
    gate = evaluate_research_quality(
        research_job(),
        backtest_result(
            dependency_status="missing",
            trade_count=0,
        ),
    )

    assert gate.status == "blocked"
    assert {
        finding["rule_code"]
        for finding in gate.findings
        if finding["severity"] == "blocking"
    } == {
        "data_dependency:cn_a_daily_bars",
        "minimum_trades",
    }
