from types import SimpleNamespace
from typing import Any, cast

from app.application.dashboard_projection import (
    build_dashboard_priority_items,
    build_dashboard_verdict,
    build_dashboard_workflow,
)
from app.schemas.dashboard import (
    DashboardDataSummaryRead,
    DashboardResearchSummaryRead,
    DashboardReviewSummaryRead,
    DashboardSettingsSummaryRead,
)
from app.schemas.trading import TradingOverviewRead


def data_summary(
    *,
    ready: int = 1,
    issues: int = 0,
    configured: int = 1,
) -> DashboardDataSummaryRead:
    return DashboardDataSummaryRead(
        data_item_count=8,
        configured_item_count=configured,
        ready_dataset_count=ready,
        degraded_dataset_count=1 if issues else 0,
        failed_dataset_count=0,
        open_quality_issue_count=issues,
        running_job_count=0,
        action_href="/data/items",
    )


def research_summary(*, active_signals: int = 1) -> DashboardResearchSummaryRead:
    return DashboardResearchSummaryRead(
        market_count=2,
        instrument_count=20,
        watchlist_item_count=5,
        quant_job_count=3,
        completed_quant_job_count=active_signals,
        running_quant_job_count=0,
    )


def settings_summary(
    *,
    emergency_stop: bool = False,
    live_trading: bool = False,
) -> DashboardSettingsSummaryRead:
    return DashboardSettingsSummaryRead(
        broker_connection_count=1,
        emergency_stop_active=emergency_stop,
        live_trading_enabled=live_trading,
        system_issue_count=0,
    )


def review_summary() -> DashboardReviewSummaryRead:
    return DashboardReviewSummaryRead(
        portfolio_id="portfolio-1",
        total_return_rate="0.01",
        open_action_item_count=0,
        daily_review_count=1,
        trade_count=1,
        trade_review_count=1,
    )


def trading_overview(**summary_overrides: int | bool) -> TradingOverviewRead:
    summary: dict[str, int | bool] = {
        "portfolio_count": 1,
        "account_count": 1,
        "block_order_plan_count": 0,
        "pending_risk_count": 0,
        "warn_order_plan_count": 0,
        "pass_order_plan_count": 0,
        "submitted_order_count": 0,
        "trade_count": 0,
        "open_order_plan_count": 0,
    }
    summary.update(summary_overrides)
    value = SimpleNamespace(
        summary=SimpleNamespace(**summary),
        context=SimpleNamespace(portfolio_id="portfolio-1"),
        pending_actions=[],
    )
    return cast(TradingOverviewRead, cast(Any, value))


def test_data_quality_block_is_the_authoritative_current_step() -> None:
    workflow = build_dashboard_workflow(
        data=data_summary(issues=2),
        research=research_summary(),
        review=review_summary(),
        settings=settings_summary(),
        trading=trading_overview(pending_risk_count=1),
    )

    assert workflow.current_step is not None
    assert workflow.current_step.key == "risk"
    assert workflow.current_step.status == "blocked"
    assert workflow.current_step.evidence == "2 个数据质量问题阻止新计划推进。"


def test_emergency_stop_overrides_other_actionable_steps() -> None:
    workflow = build_dashboard_workflow(
        data=data_summary(ready=0, configured=0),
        research=research_summary(active_signals=0),
        review=None,
        settings=settings_summary(emergency_stop=True),
        trading=trading_overview(account_count=0, portfolio_count=0),
    )

    assert workflow.current_step is not None
    assert workflow.current_step.key == "risk"
    assert workflow.current_step.status == "blocked"
    assert workflow.steps[4].status == "blocked"


def test_decision_waits_until_a_proposal_passes_risk() -> None:
    workflow = build_dashboard_workflow(
        data=data_summary(),
        research=research_summary(active_signals=0),
        review=review_summary(),
        settings=settings_summary(),
        trading=trading_overview(),
    )

    execution = next(step for step in workflow.steps if step.key == "execution")
    assert execution.status == "waiting"
    assert execution.evidence == "等待调整建议通过风险检查。"
    assert execution.href == "/decisions/proposals"


def test_risk_recovery_exposes_manual_decision_action() -> None:
    workflow = build_dashboard_workflow(
        data=data_summary(),
        research=research_summary(),
        review=review_summary(),
        settings=settings_summary(),
        trading=trading_overview(pass_order_plan_count=1, open_order_plan_count=1),
    )

    risk = next(step for step in workflow.steps if step.key == "risk")
    execution = next(step for step in workflow.steps if step.key == "execution")
    assert risk.status == "completed"
    assert risk.href == "/decisions/proposals"
    assert execution.status == "action"
    assert execution.action_label == "确认投资决定"
    assert execution.href == "/decisions/proposals"


def test_external_execution_fact_links_to_concrete_workspace() -> None:
    workflow = build_dashboard_workflow(
        data=data_summary(),
        research=research_summary(),
        review=review_summary(),
        settings=settings_summary(),
        trading=trading_overview(submitted_order_count=1),
    )

    execution = next(step for step in workflow.steps if step.key == "execution")
    assert execution.href == "/decisions/external-facts"


def test_priority_and_verdict_keep_safety_first() -> None:
    items = build_dashboard_priority_items(
        data=data_summary(issues=2),
        research=research_summary(),
        review=review_summary(),
        settings=settings_summary(emergency_stop=True, live_trading=True),
        trading=trading_overview(pending_risk_count=1),
    )

    assert items[0].title == "交易安全门已启用"
    verdict = build_dashboard_verdict(items)
    assert verdict.tone == "failed"
    assert verdict.label == "先暂停交易动作"
