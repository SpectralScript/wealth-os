from collections import Counter
from datetime import date, datetime, time

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.time import now_china
from app.models import (
    Account,
    BrokerConnection,
    BrokerSafetySwitch,
    DataQualityIssue,
    Order,
    OrderPlan,
    Portfolio,
    Position,
    RiskCheckResult,
    Signal,
    Trade,
)
from app.schemas.broker import BrokerConnectionRead, BrokerSafetySwitchRead, BrokerStatusRead
from app.schemas.datahub import DataQualityIssueRead
from app.schemas.order import OrderPlanRead, OrderRead, TradeRead
from app.schemas.portfolio import PortfolioRead, PortfolioSummaryRead, PositionRead
from app.schemas.risk import RiskCheckResultRead
from app.schemas.trading import (
    TradingAccountRead,
    TradingContextRead,
    TradingOverviewRead,
    TradingOverviewSummaryRead,
    TradingPendingActionRead,
    TradingTimelineItemRead,
)
from app.services.portfolio import summarize_portfolio

OPEN_PLAN_STATUSES = {"draft", "risk_checked", "approved", "submitted"}
ORDER_STATUS_LABELS = {
    "canceled": "已撤销",
    "filled": "已成交",
    "partially_filled": "部分成交",
    "pending_submit": "待提交",
    "rejected": "已拒绝",
    "submitted": "已提交",
}
RISK_STATUS_LABELS = {
    "BLOCK": "阻断",
    "PASS": "通过",
    "PENDING": "待预检查",
    "WARN": "警告",
}
SIDE_LABELS = {
    "buy": "买入",
    "sell": "卖出",
}


def build_trading_overview(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None = None,
    account_id: str | None = None,
    trade_date: date,
    broker_type: str = "simulated",
    environment: str = "sandbox",
) -> TradingOverviewRead:
    portfolios = _list_portfolios(db, user_id=user_id)
    selected_portfolio = _select_portfolio(portfolios, portfolio_id)
    accounts = _list_accounts(db, selected_portfolio)
    selected_account_id = _select_account_id(accounts, account_id)
    positions = _list_positions(db, selected_portfolio)
    order_plans = _list_order_plans(db, user_id=user_id, portfolio=selected_portfolio)
    orders = _list_orders(
        db,
        user_id=user_id,
        portfolio=selected_portfolio,
        account_id=selected_account_id,
    )
    trades = _list_trades(
        db,
        user_id=user_id,
        portfolio=selected_portfolio,
        account_id=selected_account_id,
    )
    risk_checks = _list_risk_checks(db, user_id=user_id, portfolio=selected_portfolio)
    data_quality_issues = _list_data_quality_issues(db, positions=positions)
    active_signals = _list_active_signals(
        db,
        positions=positions,
        order_plans=order_plans,
        trade_date=trade_date,
    )
    broker_status = _build_broker_status(db, user_id=user_id, portfolio=selected_portfolio)
    risk_summary = Counter(check.status for check in risk_checks)

    pending_actions = _build_pending_actions(
        broker_status=broker_status,
        order_plans=order_plans,
        orders=orders,
        data_quality_issues=data_quality_issues,
        active_signals=active_signals,
    )
    timeline = _build_timeline(
        order_plans=order_plans,
        orders=orders,
        trades=trades,
        risk_checks=risk_checks,
    )

    portfolio_summary = (
        PortfolioSummaryRead(**summarize_portfolio(db, selected_portfolio).__dict__)
        if selected_portfolio is not None
        else None
    )

    return TradingOverviewRead(
        context=TradingContextRead(
            portfolio_id=selected_portfolio.id if selected_portfolio is not None else None,
            account_id=selected_account_id,
            trade_date=trade_date,
            broker_type=broker_type,
            environment=environment,
        ),
        summary=TradingOverviewSummaryRead(
            portfolio_count=len(portfolios),
            account_count=len(accounts),
            position_count=len(positions),
            open_order_plan_count=sum(plan.status in OPEN_PLAN_STATUSES for plan in order_plans),
            pending_risk_count=sum(plan.risk_status == "PENDING" for plan in order_plans),
            pass_order_plan_count=sum(plan.risk_status == "PASS" for plan in order_plans),
            warn_order_plan_count=sum(plan.risk_status == "WARN" for plan in order_plans),
            block_order_plan_count=sum(plan.risk_status == "BLOCK" for plan in order_plans),
            submitted_order_count=sum(order.status == "submitted" for order in orders),
            filled_order_count=sum(order.status == "filled" for order in orders),
            trade_count=len(trades),
            risk_check_count=len(risk_checks),
            open_data_quality_issue_count=len(data_quality_issues),
            emergency_stop_active=broker_status.emergency_stop_active,
            live_trading_enabled=broker_status.live_trading_enabled,
        ),
        portfolios=[PortfolioRead.model_validate(portfolio) for portfolio in portfolios],
        accounts=[TradingAccountRead.model_validate(account) for account in accounts],
        portfolio_summary=portfolio_summary,
        positions=[PositionRead.model_validate(position) for position in positions],
        order_plans=[OrderPlanRead.model_validate(plan) for plan in order_plans],
        orders=[OrderRead.model_validate(order) for order in orders],
        trades=[TradeRead.model_validate(trade) for trade in trades],
        risk_checks=[RiskCheckResultRead.model_validate(check) for check in risk_checks],
        risk_summary={key: risk_summary.get(key, 0) for key in ("PASS", "WARN", "BLOCK")},
        broker_status=broker_status,
        data_quality_issues=[
            DataQualityIssueRead.model_validate(issue) for issue in data_quality_issues
        ],
        pending_actions=pending_actions,
        timeline=timeline,
    )


def _list_portfolios(db: Session, *, user_id: str) -> list[Portfolio]:
    return list(
        db.scalars(
            select(Portfolio)
            .where(Portfolio.user_id == user_id)
            .order_by(Portfolio.created_at.asc(), Portfolio.id.asc())
        )
    )


def _select_portfolio(portfolios: list[Portfolio], portfolio_id: str | None) -> Portfolio | None:
    if not portfolios:
        return None
    if portfolio_id is None:
        return portfolios[0]
    return next(
        (portfolio for portfolio in portfolios if portfolio.id == portfolio_id),
        portfolios[0],
    )


def _list_accounts(db: Session, portfolio: Portfolio | None) -> list[Account]:
    if portfolio is None:
        return []
    return list(
        db.scalars(
            select(Account)
            .where(Account.portfolio_id == portfolio.id)
            .order_by(Account.created_at.asc(), Account.id.asc())
        )
    )


def _select_account_id(accounts: list[Account], account_id: str | None) -> str | None:
    if account_id and any(account.id == account_id for account in accounts):
        return account_id
    return accounts[0].id if accounts else None


def _list_positions(db: Session, portfolio: Portfolio | None) -> list[Position]:
    if portfolio is None:
        return []
    return list(
        db.scalars(
            select(Position)
            .where(Position.portfolio_id == portfolio.id)
            .order_by(Position.market.asc(), Position.symbol.asc())
        )
    )


def _list_order_plans(
    db: Session,
    *,
    user_id: str,
    portfolio: Portfolio | None,
) -> list[OrderPlan]:
    statement = select(OrderPlan).where(OrderPlan.user_id == user_id)
    if portfolio is not None:
        statement = statement.where(OrderPlan.portfolio_id == portfolio.id)
    return list(
        db.scalars(
            statement.order_by(OrderPlan.created_at.desc(), OrderPlan.id.asc()).limit(50)
        )
    )


def _list_orders(
    db: Session,
    *,
    user_id: str,
    portfolio: Portfolio | None,
    account_id: str | None,
) -> list[Order]:
    statement = select(Order).where(Order.user_id == user_id)
    if portfolio is not None:
        statement = statement.where(Order.portfolio_id == portfolio.id)
    if account_id is not None:
        statement = statement.where(Order.account_id == account_id)
    return list(
        db.scalars(statement.order_by(Order.created_at.desc(), Order.id.asc()).limit(50))
    )


def _list_trades(
    db: Session,
    *,
    user_id: str,
    portfolio: Portfolio | None,
    account_id: str | None,
) -> list[Trade]:
    statement = (
        select(Trade)
        .options(selectinload(Trade.order).selectinload(Order.order_plan))
        .where(Trade.user_id == user_id)
    )
    if portfolio is not None:
        statement = statement.where(Trade.portfolio_id == portfolio.id)
    if account_id is not None:
        statement = statement.where(Trade.account_id == account_id)
    return list(
        db.scalars(statement.order_by(Trade.traded_at.desc(), Trade.id.asc()).limit(50))
    )


def _list_risk_checks(
    db: Session,
    *,
    user_id: str,
    portfolio: Portfolio | None,
) -> list[RiskCheckResult]:
    statement = select(RiskCheckResult).join(Portfolio).where(Portfolio.user_id == user_id)
    if portfolio is not None:
        statement = statement.where(RiskCheckResult.portfolio_id == portfolio.id)
    return list(
        db.scalars(
            statement.order_by(
                RiskCheckResult.checked_at.desc(),
                RiskCheckResult.id.asc(),
            ).limit(50)
        )
    )


def _list_data_quality_issues(db: Session, *, positions: list[Position]) -> list[DataQualityIssue]:
    symbols = {position.symbol for position in positions}
    statement = select(DataQualityIssue).where(DataQualityIssue.status == "OPEN")
    if symbols:
        statement = statement.where(
            or_(DataQualityIssue.symbol.in_(symbols), DataQualityIssue.symbol.is_(None))
        )
    return list(
        db.scalars(
            statement.order_by(
                DataQualityIssue.created_at.desc(),
                DataQualityIssue.id.asc(),
            ).limit(20)
        )
    )


def _list_active_signals(
    db: Session,
    *,
    positions: list[Position],
    order_plans: list[OrderPlan],
    trade_date: date,
) -> list[Signal]:
    relevant_pairs = {
        (position.market, position.symbol)
        for position in positions
    } | {
        (plan.market, plan.symbol)
        for plan in order_plans
        if plan.status in OPEN_PLAN_STATUSES
    }
    if not relevant_pairs:
        return []

    trade_day_start = datetime.combine(trade_date, time.min)
    pair_filters = [
        (Signal.market == market) & (Signal.symbol == symbol)
        for market, symbol in sorted(relevant_pairs)
    ]
    return list(
        db.scalars(
            select(Signal)
            .where(
                Signal.status == "active",
                Signal.signal_date <= trade_date,
                or_(Signal.expires_at.is_(None), Signal.expires_at >= trade_day_start),
                or_(*pair_filters),
            )
            .order_by(Signal.signal_date.desc(), Signal.created_at.desc(), Signal.id.asc())
            .limit(20)
        )
    )


def _build_broker_status(
    db: Session,
    *,
    user_id: str,
    portfolio: Portfolio | None,
) -> BrokerStatusRead:
    switches = _list_visible_safety_switches(db, user_id=user_id, portfolio=portfolio)
    connections = list(
        db.scalars(
            select(BrokerConnection)
            .where(BrokerConnection.user_id == user_id)
            .order_by(BrokerConnection.created_at.desc(), BrokerConnection.id.asc())
        )
    )
    return BrokerStatusRead(
        live_trading_enabled=get_settings().broker_live_trading_enabled,
        emergency_stop_active=any(
            switch.switch_code == "emergency_stop" and switch.is_active for switch in switches
        ),
        connections=[BrokerConnectionRead.model_validate(connection) for connection in connections],
        safety_switches=[BrokerSafetySwitchRead.model_validate(switch) for switch in switches],
    )


def _list_visible_safety_switches(
    db: Session,
    *,
    user_id: str,
    portfolio: Portfolio | None,
) -> list[BrokerSafetySwitch]:
    portfolio_ids = select(Portfolio.id).where(Portfolio.user_id == user_id)
    statement = select(BrokerSafetySwitch).where(
        or_(
            BrokerSafetySwitch.scope_type.in_(["global", "adapter"]),
            BrokerSafetySwitch.portfolio_id.in_(portfolio_ids),
        )
    )
    if portfolio is not None:
        statement = statement.where(
            or_(
                BrokerSafetySwitch.scope_type.in_(["global", "adapter"]),
                BrokerSafetySwitch.portfolio_id == portfolio.id,
            )
        )
    return list(
        db.scalars(
            statement.order_by(BrokerSafetySwitch.created_at.desc(), BrokerSafetySwitch.id.asc())
        )
    )


def _build_pending_actions(
    *,
    broker_status: BrokerStatusRead,
    order_plans: list[OrderPlan],
    orders: list[Order],
    data_quality_issues: list[DataQualityIssue],
    active_signals: list[Signal],
) -> list[TradingPendingActionRead]:
    actions: list[TradingPendingActionRead] = []
    planned_signal_ids = {
        plan.source_id
        for plan in order_plans
        if plan.source_type in {"strategy_signal", "signal"} and plan.source_id
    }
    if broker_status.emergency_stop_active:
        actions.append(
            TradingPendingActionRead(
                action_type="emergency_stop",
                severity="critical",
                title="紧急停止已启用",
                description="当前安全开关处于启用状态，提交交易计划前需要确认约束原因。",
                subject_type="broker_safety",
            )
        )
    for plan in order_plans:
        if plan.risk_status == "PENDING":
            actions.append(
                TradingPendingActionRead(
                    action_type="risk_check_required",
                    severity="warning",
                    title=f"{plan.symbol} 需要执行交易前检查",
                    description="交易计划尚未完成预检查，确认前需要先生成检查结果。",
                    subject_type="order_plan",
                    subject_id=plan.id,
                )
            )
        if plan.risk_status == "WARN" and not plan.warn_reason:
            actions.append(
                TradingPendingActionRead(
                    action_type="warn_reason_required",
                    severity="warning",
                    title=f"{plan.symbol} 需要填写预警说明",
                    description="预警检查结果确认前必须补充人工说明。",
                    subject_type="order_plan",
                    subject_id=plan.id,
                )
            )
    for signal in active_signals:
        if signal.id in planned_signal_ids:
            continue
        actions.append(
            TradingPendingActionRead(
                action_type="signal_confirmation_required",
                severity="warning",
                title=f"{signal.symbol} 有活跃研究信号待确认",
                description=(
                    f"策略信号 {signal.direction} 置信度 {signal.confidence}，"
                    "需要确认数据口径、标的画像和交易前约束后再生成或调整交易计划。"
                ),
                subject_type="strategy_signal",
                subject_id=signal.id,
            )
        )
    for order in orders:
        if order.status == "submitted":
            actions.append(
                TradingPendingActionRead(
                    action_type="submitted_order_pending_fill",
                    severity="info",
                    title=f"{order.symbol} 已提交待成交",
                    description="执行订单已提交，等待成交或状态同步。",
                    subject_type="order",
                    subject_id=order.id,
                )
            )
    if data_quality_issues:
        actions.append(
            TradingPendingActionRead(
                action_type="data_quality_issue",
                severity="warning",
                title="存在未关闭的数据质量问题",
                description=f"{len(data_quality_issues)} 个数据质量问题可能影响交易判断。",
                subject_type="data_quality",
            )
        )
    return actions


def _build_timeline(
    *,
    order_plans: list[OrderPlan],
    orders: list[Order],
    trades: list[Trade],
    risk_checks: list[RiskCheckResult],
) -> list[TradingTimelineItemRead]:
    items: list[TradingTimelineItemRead] = []
    for plan in order_plans:
        items.append(
            TradingTimelineItemRead(
                id=f"plan-{plan.id}",
                item_type="order_plan",
                title=f"{plan.symbol} 交易计划",
                description=(
                    f"{_side_label(plan.side)} {plan.quantity}，"
                    f"预检查状态 {_risk_status_label(plan.risk_status)}"
                ),
                occurred_at=plan.updated_at,
                status=plan.status,
                subject_id=plan.id,
            )
        )
    for order in orders:
        items.append(
            TradingTimelineItemRead(
                id=f"order-{order.id}",
                item_type="order",
                title=f"{order.symbol} 执行订单：{_order_status_label(order.status)}",
                description=f"{order.broker_type} · {order.idempotency_key}",
                occurred_at=order.filled_at or order.submitted_at or order.updated_at,
                status=order.status,
                subject_id=order.id,
            )
        )
    for trade in trades:
        items.append(
            TradingTimelineItemRead(
                id=f"trade-{trade.id}",
                item_type="trade",
                title=f"{trade.symbol} 成交",
                description=f"{trade.quantity} 股 · {trade.amount} {trade.currency}",
                occurred_at=trade.traded_at,
                status="filled",
                subject_id=trade.id,
            )
        )
    for check in risk_checks:
        items.append(
            TradingTimelineItemRead(
                id=f"risk-{check.id}",
                item_type="risk_check",
                title=f"{check.check_type} {check.status}",
                description=check.message,
                occurred_at=check.checked_at or now_china(),
                status=check.status,
                subject_id=check.id,
            )
        )
    return sorted(items, key=lambda item: item.occurred_at, reverse=True)[:50]


def _order_status_label(status: str) -> str:
    return ORDER_STATUS_LABELS.get(status, status)


def _risk_status_label(status: str) -> str:
    return RISK_STATUS_LABELS.get(status, status)


def _side_label(side: str) -> str:
    return SIDE_LABELS.get(side, side)
