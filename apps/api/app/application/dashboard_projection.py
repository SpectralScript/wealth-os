from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import cast

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.catalog.stock_research import STOCK_RESEARCH_DATA_ITEM_SPECS
from app.models import (
    BacktestRun,
    DataJob,
    DataQualityIssue,
    DataSourceSelection,
    Instrument,
    Market,
    Signal,
    Strategy,
    StrategyVersion,
    Watchlist,
    WatchlistItem,
)
from app.schemas.dashboard import (
    DashboardActionRead,
    DashboardDatasetRead,
    DashboardDataSummaryRead,
    DashboardProjectionRead,
    DashboardResearchSummaryRead,
    DashboardReviewSummaryRead,
    DashboardSettingsSummaryRead,
    DashboardTone,
    DashboardTradingSummaryRead,
    DashboardVerdictRead,
    DashboardWorkflowIconKey,
    DashboardWorkflowRead,
    DashboardWorkflowStepRead,
)
from app.schemas.trading import TradingOverviewRead
from app.services.reviews import build_review_overview
from app.services.system_status import build_system_status
from app.services.trading import build_trading_overview

DATASET_NAMES = {
    item.code: item.name
    for item in STOCK_RESEARCH_DATA_ITEM_SPECS
}
DATASET_NAMES["global_etf_holding_snapshots"] = "ETF 正式持仓与申赎篮子"
DATASET_STATUS_RANK = {
    "failed": 0,
    "degraded": 1,
    "running": 2,
    "ready": 3,
    "configured": 4,
    "not_configured": 5,
}


def build_dashboard_projection(db: Session, *, user_id: str) -> DashboardProjectionRead:
    as_of = now_china()
    trading = build_trading_overview(
        db,
        user_id=user_id,
        trade_date=as_of.date(),
    )
    data = build_dashboard_data_summary(db)
    research = build_dashboard_research_summary(db, user_id=user_id)
    system_status = build_system_status(get_settings(), db)
    settings = DashboardSettingsSummaryRead(
        broker_connection_count=len(trading.broker_status.connections),
        emergency_stop_active=trading.broker_status.emergency_stop_active,
        live_trading_enabled=trading.broker_status.live_trading_enabled,
        system_issue_count=sum(
            component.status != "ok"
            for component in (
                system_status.database,
                system_status.backups,
                system_status.deployment,
                system_status.strategy_health_alerting,
            )
        ),
    )
    review = build_dashboard_review_summary(
        db,
        user_id=user_id,
        portfolio_id=trading.context.portfolio_id,
        today=as_of.date(),
    )
    workflow = build_dashboard_workflow(
        data=data,
        research=research,
        review=review,
        settings=settings,
        trading=trading,
    )
    priority_items = build_dashboard_priority_items(
        data=data,
        research=research,
        review=review,
        settings=settings,
        trading=trading,
    )
    return DashboardProjectionRead(
        as_of=as_of,
        trading=build_dashboard_trading_summary(trading),
        data=data,
        research=research,
        settings=settings,
        review=review,
        verdict=build_dashboard_verdict(priority_items),
        priority_items=priority_items,
        workflow=workflow,
    )


def build_dashboard_trading_summary(
    trading: TradingOverviewRead,
) -> DashboardTradingSummaryRead:
    return DashboardTradingSummaryRead(
        summary=trading.summary,
        portfolio_summary=trading.portfolio_summary,
        positions=trading.positions[:5],
        risk_summary=trading.risk_summary,
        timeline=trading.timeline[:5],
    )


def build_dashboard_data_summary(db: Session) -> DashboardDataSummaryRead:
    jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at.desc(), DataJob.id.asc())))
    issues = list(
        db.scalars(
            select(DataQualityIssue)
            .where(DataQualityIssue.status == "OPEN")
            .order_by(DataQualityIssue.created_at.desc(), DataQualityIssue.id.asc())
        )
    )
    selections = list(
        db.scalars(
            select(DataSourceSelection).where(
                DataSourceSelection.is_enabled.is_(True),
                DataSourceSelection.purpose == "primary",
            )
        )
    )

    latest_jobs: dict[str, DataJob] = {}
    issues_by_dataset: dict[str, list[DataQualityIssue]] = defaultdict(list)
    for job in jobs:
        latest_jobs.setdefault(job.dataset, job)
    for issue in issues:
        issues_by_dataset[issue.dataset].append(issue)

    configured_codes = {selection.dataset for selection in selections}
    observed_codes = set(latest_jobs) | set(issues_by_dataset) | configured_codes
    catalog_codes = set(DATASET_NAMES)
    dataset_codes = catalog_codes | observed_codes
    datasets = [
        build_dashboard_dataset(
            code=code,
            configured=code in configured_codes,
            latest_job=latest_jobs.get(code),
            issues=issues_by_dataset.get(code, []),
        )
        for code in sorted(dataset_codes)
    ]
    visible_datasets = sorted(
        (
            dataset
            for dataset in datasets
            if dataset.code in observed_codes or dataset.status != "not_configured"
        ),
        key=lambda item: (DATASET_STATUS_RANK.get(item.status, 9), item.code),
    )[:4]
    failed_count = sum(dataset.status == "failed" for dataset in datasets)
    degraded_count = sum(dataset.status == "degraded" for dataset in datasets)
    return DashboardDataSummaryRead(
        data_item_count=len(dataset_codes),
        configured_item_count=len(configured_codes),
        ready_dataset_count=sum(dataset.status == "ready" for dataset in datasets),
        degraded_dataset_count=degraded_count,
        failed_dataset_count=failed_count,
        open_quality_issue_count=len(issues),
        running_job_count=sum(job.status in {"queued", "running"} for job in jobs),
        action_href="/data/items" if issues else "/data/runs",
        datasets=visible_datasets,
    )


def build_dashboard_dataset(
    *,
    code: str,
    configured: bool,
    latest_job: DataJob | None,
    issues: list[DataQualityIssue],
) -> DashboardDatasetRead:
    worst_severity = {
        issue.severity.lower()
        for issue in issues
    }
    if worst_severity & {"critical", "error"}:
        status = "failed"
        reason = "存在阻断级数据质量问题。"
    elif issues:
        status = "degraded"
        reason = "存在待处理的数据质量问题。"
    elif latest_job is not None and latest_job.status == "failed":
        status = "failed"
        reason = latest_job.error_message or "最近一次同步失败。"
    elif latest_job is not None and latest_job.status in {"queued", "running"}:
        status = "running"
        reason = "数据同步任务正在运行。"
    elif latest_job is not None and latest_job.status == "completed":
        status = "ready"
        reason = "最近一次同步已经完成。"
    elif configured:
        status = "configured"
        reason = "主数据源已配置，等待首次同步。"
    else:
        status = "not_configured"
        reason = "尚未配置主数据源。"
    return DashboardDatasetRead(
        code=code,
        name=DATASET_NAMES.get(code, code),
        status=status,
        status_reason=reason,
        latest_data_at=latest_job.finished_at if latest_job is not None else None,
        open_quality_issue_count=len(issues),
    )


def build_dashboard_research_summary(
    db: Session,
    *,
    user_id: str,
) -> DashboardResearchSummaryRead:
    visible_strategy_ids = select(Strategy.id).where(
        or_(Strategy.owner_user_id == user_id, Strategy.owner_user_id.is_(None))
    )
    visible_version_ids = select(StrategyVersion.id).where(
        StrategyVersion.strategy_id.in_(visible_strategy_ids)
    )
    market_count = db.scalar(select(func.count(Market.id))) or 0
    instrument_count = db.scalar(select(func.count(Instrument.id))) or 0
    watchlist_item_count = (
        db.scalar(
            select(func.count(WatchlistItem.id))
            .join(Watchlist, WatchlistItem.watchlist_id == Watchlist.id)
            .where(Watchlist.user_id == user_id)
        )
        or 0
    )
    strategy_count = (
        db.scalar(select(func.count(Strategy.id)).where(Strategy.id.in_(visible_strategy_ids))) or 0
    )
    backtest_count = (
        db.scalar(
            select(func.count(BacktestRun.id)).where(
                or_(
                    BacktestRun.owner_user_id == user_id,
                    BacktestRun.owner_user_id.is_(None),
                )
            )
        )
        or 0
    )
    active_signal_count = (
        db.scalar(
            select(func.count(Signal.id)).where(
                Signal.strategy_version_id.in_(visible_version_ids),
                Signal.status == "active",
            )
        )
        or 0
    )
    return DashboardResearchSummaryRead(
        market_count=market_count,
        instrument_count=instrument_count,
        watchlist_item_count=watchlist_item_count,
        strategy_count=strategy_count,
        backtest_count=backtest_count,
        active_signal_count=active_signal_count,
    )


def build_dashboard_review_summary(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None,
    today: date,
) -> DashboardReviewSummaryRead | None:
    if portfolio_id is None:
        return None
    start = today.replace(day=1)
    end = today.replace(day=monthrange(today.year, today.month)[1])
    overview = build_review_overview(
        db,
        user_id=user_id,
        portfolio_id=portfolio_id,
        start=start,
        end=end,
    )
    return DashboardReviewSummaryRead(
        portfolio_id=portfolio_id,
        total_return_rate=Decimal(str(overview["total_return_rate"])),
        open_action_item_count=cast(int, overview["open_action_item_count"]),
        daily_review_count=cast(int, overview["daily_review_count"]),
        trade_count=cast(int, overview["trade_count"]),
        trade_review_count=cast(int, overview["trade_review_count"]),
    )


def build_dashboard_workflow(
    *,
    data: DashboardDataSummaryRead,
    research: DashboardResearchSummaryRead,
    review: DashboardReviewSummaryRead | None,
    settings: DashboardSettingsSummaryRead,
    trading: TradingOverviewRead,
) -> DashboardWorkflowRead:
    steps = [
        build_data_step(data),
        build_ledger_step(trading),
        build_research_step(data=data, research=research),
        build_plan_and_risk_step(
            data=data,
            research=research,
            settings=settings,
            trading=trading,
        ),
        build_execution_step(settings=settings, trading=trading),
        build_review_step(review=review, trading=trading),
    ]
    current_key = next(
        (
            step.key
            for step in steps
            if step.key == "risk" and step.status == "blocked"
        ),
        None,
    )
    if current_key is None:
        current_key = next((step.key for step in steps if step.status == "blocked"), None)
    if current_key is None:
        current_key = next((step.key for step in steps if step.status == "action"), None)
    resolved = [
        step.model_copy(update={"is_current": step.key == current_key})
        for step in steps
    ]
    return DashboardWorkflowRead(
        completed_count=sum(step.status == "completed" for step in resolved),
        total_count=len(resolved),
        current_step=next((step for step in resolved if step.is_current), None),
        steps=resolved,
    )


def build_data_step(data: DashboardDataSummaryRead) -> DashboardWorkflowStepRead:
    if data.open_quality_issue_count > 0:
        return workflow_step(
            key="data",
            title="建立可信数据基础",
            description="数据质量问题可能改变信号、风控和绩效口径，修复前不推进新计划。",
            evidence=(
                f"{data.ready_dataset_count} 个数据集可用，"
                f"{data.open_quality_issue_count} 个质量问题待处理。"
            ),
            href=data.action_href,
            icon_key="data",
            status="action",
            status_label="质量待处理",
            action_label="处理数据质量",
        )
    if data.configured_item_count == 0:
        return workflow_step(
            key="data",
            title="建立可信数据基础",
            description="选择至少一个核心数据项的主数据源，再执行首次同步。",
            evidence=f"{data.data_item_count} 个数据项中尚无主数据源配置。",
            href="/data/sources",
            icon_key="data",
            status="action",
            status_label="需要配置",
            action_label="配置主数据源",
        )
    if data.ready_dataset_count == 0:
        return workflow_step(
            key="data",
            title="建立可信数据基础",
            description="主数据源已经保存，下一步执行同步并形成可追溯的数据证据。",
            evidence=f"{data.configured_item_count} 个数据项已配置，尚无可用数据集。",
            href="/data/runs",
            icon_key="data",
            status="action",
            status_label="等待首次同步",
            action_label="执行首次同步",
        )
    return workflow_step(
        key="data",
        title="建立可信数据基础",
        description="数据来源、同步和质量证据已经具备，可继续研究判断。",
        evidence=f"{data.ready_dataset_count} 个数据集可用，当前无开放质量问题。",
        href="/data/items",
        icon_key="data",
        status="completed",
        status_label="已就绪",
        action_label="查看数据证据",
    )


def build_ledger_step(trading: TradingOverviewRead) -> DashboardWorkflowStepRead:
    if trading.summary.account_count == 0:
        return workflow_step(
            key="ledger",
            title="建立模拟投资账本",
            description="创建组合和模拟现金账户，承接计划、风控、持仓和复盘事实。",
            evidence="尚无账本账户；此动作不会开启实盘交易。",
            href="/settings/trading-access",
            icon_key="ledger",
            status="action",
            status_label="需要初始化",
            action_label="创建模拟账本",
            action_type="portfolio-setup",
        )
    return workflow_step(
        key="ledger",
        title="建立模拟投资账本",
        description="组合与账户边界已经明确，可以记录现金、持仓和计划。",
        evidence=(
            f"{trading.summary.portfolio_count} 个组合，"
            f"{trading.summary.account_count} 个账本账户。"
        ),
        href="/trading/positions",
        icon_key="ledger",
        status="completed",
        status_label="已建立",
        action_label="查看账户与持仓",
    )


def build_research_step(
    *,
    data: DashboardDataSummaryRead,
    research: DashboardResearchSummaryRead,
) -> DashboardWorkflowStepRead:
    if data.ready_dataset_count == 0:
        return waiting_step(
            key="research",
            title="形成可复现研究结论",
            evidence="上游数据尚未达到可研究状态。",
            href="/research/overview",
            icon_key="research",
            status_label="等待数据",
        )
    if research.market_count == 0:
        return research_action("尚未配置市场规则。", "/research/market-rules", "补齐市场规则")
    if research.instrument_count == 0 or research.watchlist_item_count == 0:
        return research_action(
            f"{research.instrument_count} 个基础标的，"
            f"{research.watchlist_item_count} 个观察标的。",
            "/research/instrument-pool",
            "建立候选标的池",
        )
    if research.strategy_count == 0:
        return research_action(
            f"{research.watchlist_item_count} 个观察标的，尚无研究策略。",
            "/research/strategy-validation",
            "创建研究策略",
        )
    if research.backtest_count == 0:
        return research_action(
            f"{research.strategy_count} 个策略，尚无回测证据。",
            "/research/strategy-validation",
            "运行策略验证",
        )
    if research.active_signal_count == 0:
        return research_action(
            f"{research.strategy_count} 个策略，{research.backtest_count} 次回测，"
            "当前无活跃信号。",
            "/research/strategy-validation",
            "生成研究信号",
        )
    return research_action(
        f"{research.active_signal_count} 条活跃信号等待研究确认。",
        "/research/signal-desk",
        "确认研究信号",
    )


def build_plan_and_risk_step(
    *,
    data: DashboardDataSummaryRead,
    research: DashboardResearchSummaryRead,
    settings: DashboardSettingsSummaryRead,
    trading: TradingOverviewRead,
) -> DashboardWorkflowStepRead:
    if settings.emergency_stop_active:
        return workflow_step(
            key="risk",
            title="形成计划并通过风控",
            description="紧急停止已经启用，任何新计划和订单都必须暂停。",
            evidence="交易安全门处于阻断状态。",
            href="/settings/trading-access",
            icon_key="risk",
            status="blocked",
            status_label="安全阻断",
            action_label="处理交易安全门",
        )
    if trading.summary.account_count == 0:
        return waiting_step(
            key="risk",
            title="形成计划并通过风控",
            evidence="等待模拟投资账本建立。",
            href="/trading/plans",
            icon_key="risk",
        )
    if data.open_quality_issue_count > 0:
        return workflow_step(
            key="risk",
            title="形成计划并通过风控",
            description="开放的数据质量问题可能改变计划数量、价格或风险边界。",
            evidence=f"{data.open_quality_issue_count} 个数据质量问题阻止新计划推进。",
            href=data.action_href,
            icon_key="risk",
            status="blocked",
            status_label="数据阻断",
            action_label="先修复数据",
        )
    summary = trading.summary
    if summary.block_order_plan_count > 0:
        return risk_action(f"{summary.block_order_plan_count} 个计划被风控阻断。", "处理阻断计划")
    if summary.pending_risk_count > 0:
        return risk_action(f"{summary.pending_risk_count} 个计划等待交易前检查。", "执行风控检查")
    if summary.warn_order_plan_count > 0:
        return risk_action(
            f"{summary.warn_order_plan_count} 个预警计划等待理由或拒绝。",
            "处理预警计划",
        )
    if summary.pass_order_plan_count > 0:
        return workflow_step(
            key="risk",
            title="形成计划并通过风控",
            description="计划已经通过交易前检查，可以进入人工确认和模拟执行。",
            evidence=f"{summary.pass_order_plan_count} 个计划已通过风控。",
            href="/trading/plans",
            icon_key="risk",
            status="completed",
            status_label="已通过",
            action_label="查看已通过计划",
        )
    if research.active_signal_count > 0:
        return workflow_step(
            key="risk",
            title="形成计划并通过风控",
            description="把已确认的研究信号转为包含理由、数量和失效条件的交易计划。",
            evidence=f"{research.active_signal_count} 条活跃信号可进入计划判断。",
            href="/trading/plans",
            icon_key="risk",
            status="action",
            status_label="等待计划",
            action_label="创建交易计划",
        )
    return waiting_step(
        key="risk",
        title="形成计划并通过风控",
        evidence="等待研究形成可执行信号。",
        href="/research/signal-desk",
        icon_key="risk",
    )


def build_execution_step(
    *,
    settings: DashboardSettingsSummaryRead,
    trading: TradingOverviewRead,
) -> DashboardWorkflowStepRead:
    summary = trading.summary
    if settings.emergency_stop_active:
        return workflow_step(
            key="execution",
            title="人工确认并模拟执行",
            description="安全门阻断期间不允许提交或模拟成交。",
            evidence="紧急停止已启用。",
            href="/settings/trading-access",
            icon_key="execution",
            status="blocked",
            status_label="禁止执行",
            action_label="检查安全门",
        )
    if summary.submitted_order_count > 0:
        return workflow_step(
            key="execution",
            title="人工确认并模拟执行",
            description="跟踪已提交订单，确认成交、撤单或异常回报。",
            evidence=f"{summary.submitted_order_count} 笔订单等待执行跟踪。",
            href="/trading/execution",
            icon_key="execution",
            status="action",
            status_label="执行中",
            action_label="跟踪订单执行",
        )
    if summary.trade_count > 0:
        return workflow_step(
            key="execution",
            title="人工确认并模拟执行",
            description="订单执行事实已经形成，可进入交易归因和复盘。",
            evidence=f"{summary.trade_count} 条成交记录。",
            href="/trading/records",
            icon_key="execution",
            status="completed",
            status_label="已形成成交",
            action_label="查看成交记录",
        )
    if summary.pass_order_plan_count > 0:
        return workflow_step(
            key="execution",
            title="人工确认并模拟执行",
            description="核对计划理由与风险结果后，由用户明确确认模拟提交。",
            evidence=f"{summary.pass_order_plan_count} 个计划可进入人工确认。",
            href="/trading/plans",
            icon_key="execution",
            status="action",
            status_label="等待确认",
            action_label="确认并提交计划",
        )
    return waiting_step(
        key="execution",
        title="人工确认并模拟执行",
        evidence="等待计划通过风控。",
        href="/trading/plans",
        icon_key="execution",
    )


def build_review_step(
    *,
    review: DashboardReviewSummaryRead | None,
    trading: TradingOverviewRead,
) -> DashboardWorkflowStepRead:
    if trading.context.portfolio_id is None:
        return waiting_step(
            key="review",
            title="完成归因与复盘",
            evidence="等待投资账本建立。",
            href="/reviews/journal",
            icon_key="review",
        )
    if review is None:
        return workflow_step(
            key="review",
            title="完成归因与复盘",
            description="恢复复盘概览后，核对成交归因、纪律和改进动作。",
            evidence="当前无法确认本期复盘覆盖情况。",
            href="/reviews/overview",
            icon_key="review",
            status="action",
            status_label="需要核对",
            action_label="检查复盘状态",
        )
    if review.trade_count > review.trade_review_count:
        return review_action(
            f"{review.trade_count - review.trade_review_count} 条成交尚未完成交易归因。",
            "/reviews/trades",
            "补充交易归因",
        )
    if review.open_action_item_count > 0:
        return review_action(
            f"{review.open_action_item_count} 个改进动作尚未闭环。",
            "/reviews/journal",
            "闭环改进动作",
        )
    if review.daily_review_count == 0:
        return review_action(
            "本期尚未形成每日复盘记录。",
            "/reviews/journal",
            "记录每日复盘",
        )
    return workflow_step(
        key="review",
        title="完成归因与复盘",
        description="成交事实、判断偏差和改进动作已经回写到下一轮决策。",
        evidence=f"{review.daily_review_count} 次每日复盘，当前无待闭环动作。",
        href="/reviews/overview",
        icon_key="review",
        status="completed",
        status_label="本期已闭环",
        action_label="查看复盘结论",
    )


def build_dashboard_priority_items(
    *,
    data: DashboardDataSummaryRead,
    research: DashboardResearchSummaryRead,
    review: DashboardReviewSummaryRead | None,
    settings: DashboardSettingsSummaryRead,
    trading: TradingOverviewRead,
) -> list[DashboardActionRead]:
    weighted: list[tuple[int, DashboardActionRead]] = []

    def add(
        weight: int,
        *,
        title: str,
        description: str,
        href: str,
        tone: DashboardTone,
        label: str,
        action_label: str,
    ) -> None:
        weighted.append(
            (
                weight,
                DashboardActionRead(
                    title=title,
                    description=description,
                    href=href,
                    tone=tone,
                    label=label,
                    action_label=action_label,
                ),
            )
        )

    if settings.emergency_stop_active:
        add(
            100,
            title="交易安全门已启用",
            description="紧急停止处于启用状态，先处理交易保护，再继续任何执行动作。",
            href="/settings/trading-access",
            tone="failed",
            label="必须先处理",
            action_label="去处理交易保护",
        )
    if settings.live_trading_enabled:
        add(
            90,
            title="实盘权限已开启",
            description="真实委托能力处于开启状态，先确认连接、账户边界和交易保护。",
            href="/settings/trading-access",
            tone="degraded",
            label="实盘权限",
            action_label="去核验实盘权限",
        )
    if trading.summary.account_count == 0:
        add(
            86,
            title="尚未建立账本账户",
            description="缺少可用于核对现金、持仓和账户边界的账本账户。",
            href="/dashboard#investment-workflow",
            tone="neutral",
            label="账本账户",
            action_label="去创建模拟账本",
        )
    if settings.system_issue_count > 0:
        add(
            65,
            title="系统运行事项需要确认",
            description=f"{settings.system_issue_count} 个系统运行组件尚未达到正常状态。",
            href="/settings/system",
            tone="degraded",
            label="系统状态",
            action_label="去检查系统运行",
        )
    for pending in trading.pending_actions:
        href = {
            "risk_check_required": "/trading/plans",
            "warn_reason_required": "/trading/plans",
            "signal_confirmation_required": "/research/signal-desk",
            "emergency_stop": "/settings/trading-access",
        }.get(pending.action_type, "/trading/risk")
        tone: DashboardTone = "failed" if pending.severity == "critical" else "degraded"
        weight = 88 if tone == "failed" else 75
        add(
            weight,
            title=pending.title,
            description=pending.description,
            href=href,
            tone=tone,
            label="必须先处理" if tone == "failed" else "待处理",
            action_label="去处理",
        )
    if data.open_quality_issue_count > 0:
        tone = "failed" if data.failed_dataset_count > 0 else "degraded"
        add(
            88 if tone == "failed" else 82,
            title="数据质量存在待处理事项",
            description=f"{data.open_quality_issue_count} 个质量问题可能影响研究、风控和绩效。",
            href=data.action_href,
            tone=tone,
            label="数据质量",
            action_label="去处理数据问题",
        )
    if research.active_signal_count > 0:
        add(
            70,
            title="有策略信号等待研究确认",
            description=f"{research.active_signal_count} 条活跃信号需要核对证据和失效条件。",
            href=research.signal_action_href,
            tone="degraded",
            label="研究信号",
            action_label="去确认研究信号",
        )
    if review is not None:
        if review.trade_count > review.trade_review_count:
            add(
                59,
                title="本期交易归因尚未覆盖",
                description=(
                    f"{review.trade_count - review.trade_review_count} 条成交尚未完成归因。"
                ),
                href="/reviews/trades",
                tone="degraded",
                label="复盘",
                action_label="去补充交易归因",
            )
        if review.open_action_item_count > 0:
            add(
                55,
                title="复盘改进动作尚未闭环",
                description=f"{review.open_action_item_count} 个改进动作尚未完成。",
                href="/reviews/journal",
                tone="degraded",
                label="复盘",
                action_label="去闭环复盘动作",
            )
        if review.daily_review_count == 0:
            add(
                60,
                title="本期尚未形成每日复盘",
                description="记录事实、判断和下一次执行前的检查项。",
                href="/reviews/journal",
                tone="degraded",
                label="复盘",
                action_label="去记录每日复盘",
            )
    return [item for _, item in sorted(weighted, key=lambda pair: pair[0], reverse=True)[:5]]


def build_dashboard_verdict(
    priority_items: list[DashboardActionRead],
) -> DashboardVerdictRead:
    if any(item.tone == "failed" for item in priority_items):
        return DashboardVerdictRead(
            tone="failed",
            label="先暂停交易动作",
            description="存在高优先级安全约束，先处理阻断项，再进入计划确认或订单执行。",
        )
    if priority_items:
        return DashboardVerdictRead(
            tone="degraded",
            label="先处理待办",
            description="今天可以继续推进，但建议按优先级先处理数据、风控和复盘事项。",
        )
    return DashboardVerdictRead(
        tone="ok",
        label="可以按流程推进",
        description="暂无必须立即处理的阻断项，可按数据、风险、计划、复盘顺序推进。",
    )


def workflow_step(**values: object) -> DashboardWorkflowStepRead:
    return DashboardWorkflowStepRead.model_validate(values)


def waiting_step(
    *,
    key: str,
    title: str,
    evidence: str,
    href: str,
    icon_key: DashboardWorkflowIconKey,
    status_label: str = "等待上游",
) -> DashboardWorkflowStepRead:
    return workflow_step(
        key=key,
        title=title,
        description="完成上游证据和门禁后，本步骤会自动进入可执行状态。",
        evidence=evidence,
        href=href,
        icon_key=icon_key,
        status="waiting",
        status_label=status_label,
    )


def research_action(
    evidence: str,
    href: str,
    action_label: str,
) -> DashboardWorkflowStepRead:
    return workflow_step(
        key="research",
        title="形成可复现研究结论",
        description="补齐当前研究证据，再决定是否把信号推进到交易计划。",
        evidence=evidence,
        href=href,
        icon_key="research",
        status="action",
        status_label="需要推进",
        action_label=action_label,
    )


def risk_action(evidence: str, action_label: str) -> DashboardWorkflowStepRead:
    return workflow_step(
        key="risk",
        title="形成计划并通过风控",
        description="计划必须完成交易前检查；阻断不可绕过，预警必须记录理由。",
        evidence=evidence,
        href="/trading/plans",
        icon_key="risk",
        status="action",
        status_label="需要处理",
        action_label=action_label,
    )


def review_action(
    evidence: str,
    href: str,
    action_label: str,
) -> DashboardWorkflowStepRead:
    return workflow_step(
        key="review",
        title="完成归因与复盘",
        description="先记录事实，再归因判断与执行偏差，最后形成下次检查项。",
        evidence=evidence,
        href=href,
        icon_key="review",
        status="action",
        status_label="需要闭环",
        action_label=action_label,
    )
