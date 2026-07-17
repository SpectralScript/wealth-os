from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.time import now_china
from app.models import Account, CashMovement, DataQualityIssue, Order, OrderPlan, Position, Trade
from app.orders.broker import BrokerAdapter, BrokerOrderRequest, SimulatedFillAdapter
from app.orders.paper import PaperBrokerAdapter
from app.orders.simulated import SimulatedBrokerAdapter
from app.orders.state_machine import transition_order, transition_order_plan
from app.services.auth import write_audit
from app.services.broker_safety import check_broker_submit_safety
from app.services.portfolio import get_portfolio, record_cash_movement, validate_cash_movement
from app.services.risk import execute_risk_check


class OrderApprovalError(ValueError):
    """Raised when an order plan cannot enter manual approval."""


class OrderPlanValidationError(ValueError):
    """Raised when an order plan draft has unsupported or incomplete input."""


def _validate_order_plan_input(
    *,
    side: str,
    order_type: str,
    quantity: Decimal,
    limit_price: Decimal | None,
) -> None:
    if side not in {"buy", "sell"}:
        raise OrderPlanValidationError("交易方向仅支持买入或卖出。")
    if order_type != "limit":
        raise OrderPlanValidationError("当前交易前检查仅支持限价单。")
    if quantity <= Decimal("0"):
        raise OrderPlanValidationError("交易数量必须大于 0。")
    if limit_price is None:
        raise OrderPlanValidationError("限价单需要填写限价。")
    if limit_price <= Decimal("0"):
        raise OrderPlanValidationError("限价必须大于 0。")


def _normalize_order_identifier(value: str) -> str:
    return value.strip().upper()


def create_order_plan(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    source_type: str,
    source_id: str | None,
    market: str,
    symbol: str,
    side: str,
    order_type: str,
    quantity: Decimal,
    limit_price: Decimal | None,
) -> OrderPlan:
    _validate_order_plan_input(
        side=side,
        order_type=order_type,
        quantity=quantity,
        limit_price=limit_price,
    )
    assert limit_price is not None
    normalized_market = _normalize_order_identifier(market)
    normalized_symbol = _normalize_order_identifier(symbol)
    if not normalized_market or not normalized_symbol:
        raise OrderPlanValidationError("市场和证券代码不能为空。")
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    estimated_amount = limit_price * quantity
    order_plan = OrderPlan(
        user_id=user_id,
        portfolio=portfolio,
        source_type=source_type,
        source_id=source_id,
        market=normalized_market,
        symbol=normalized_symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        limit_price=limit_price,
        estimated_amount=estimated_amount,
        status="draft",
        risk_status="PENDING",
    )
    db.add(order_plan)
    db.flush()
    db.refresh(order_plan)
    return order_plan


def list_order_plans(
    db: Session,
    *,
    user_id: str,
    limit: int = 50,
    offset: int = 0,
) -> list[OrderPlan]:
    return list(
        db.scalars(
            select(OrderPlan)
            .where(OrderPlan.user_id == user_id)
            .order_by(OrderPlan.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_orders(
    db: Session,
    *,
    user_id: str,
    limit: int = 50,
    offset: int = 0,
) -> list[Order]:
    return list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def list_trades(
    db: Session,
    *,
    user_id: str,
    trade_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Trade]:
    stmt = (
        select(Trade)
        .options(selectinload(Trade.order).selectinload(Order.order_plan))
        .where(Trade.user_id == user_id)
    )
    if trade_id:
        stmt = stmt.where(Trade.id == trade_id)
    return list(
        db.scalars(
            stmt.order_by(Trade.traded_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


def run_order_plan_risk_check(
    db: Session,
    *,
    order_plan: OrderPlan,
    trade_date: date,
    check_type: str = "cash_check",
) -> object:
    if order_plan.limit_price is None:
        raise ValueError("限价单需要价格才能执行风控。")
    result = execute_risk_check(
        db,
        portfolio=order_plan.portfolio,
        check_type=check_type,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        quantity=int(order_plan.quantity),
        price=order_plan.limit_price,
        trade_date=trade_date,
    )
    order_plan.risk_status = result.status
    order_plan.risk_result = result
    if result.status in {"PASS", "WARN"} and order_plan.status == "draft":
        order_plan.status = transition_order_plan(order_plan.status, "risk_checked")
    db.flush()
    db.refresh(order_plan)
    return result


def approve_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    warn_reason: str | None = None,
    broker_type: str = "simulated",
    environment: str = "sandbox",
    settings: Settings | None = None,
) -> OrderPlan:
    normalized_warn_reason = warn_reason.strip() if warn_reason is not None else None
    if order_plan.risk_status == "BLOCK":
        raise OrderApprovalError("BLOCK 风控结果不允许批准订单草稿。")
    if order_plan.risk_status == "WARN" and not normalized_warn_reason:
        raise OrderApprovalError("WARN 风控结果批准前必须填写说明。")
    if order_plan.risk_status not in {"PASS", "WARN"}:
        raise OrderApprovalError("订单草稿必须先通过风控检查。")

    data_quality_issues = _list_open_data_quality_issues_for_plan(db, order_plan=order_plan)
    if data_quality_issues:
        _write_data_quality_block_audit(
            db,
            order_plan=order_plan,
            action="orders.plan_approve_blocked",
            message="交易计划批准被数据质量问题阻断。",
            data_quality_issues=data_quality_issues,
        )
        raise OrderApprovalError("交易计划批准被数据质量问题阻断。")

    decision = check_broker_submit_safety(
        db,
        user_id=order_plan.user_id,
        portfolio_id=order_plan.portfolio_id,
        broker_type=broker_type,
        environment=environment,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        quantity=order_plan.quantity,
        price=order_plan.limit_price,
        settings=settings,
    )
    if decision.status == "BLOCK":
        raise OrderApprovalError("交易计划批准被交易安全门阻断。")

    order_plan.status = transition_order_plan(order_plan.status, "approved")
    order_plan.warn_reason = normalized_warn_reason
    order_plan.approved_at = now_china()
    write_audit(
        db,
        action="orders.plan_approve",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单草稿已人工批准。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "risk_status": order_plan.risk_status,
            "warn_reason": normalized_warn_reason,
        },
    )
    db.flush()
    db.refresh(order_plan)
    return order_plan


def _list_open_data_quality_issues_for_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
) -> list[DataQualityIssue]:
    return list(
        db.scalars(
            select(DataQualityIssue)
            .where(
                DataQualityIssue.status == "OPEN",
                or_(
                    DataQualityIssue.market == order_plan.market,
                    DataQualityIssue.market.is_(None),
                ),
                or_(
                    DataQualityIssue.symbol == order_plan.symbol,
                    DataQualityIssue.symbol.is_(None),
                ),
            )
            .order_by(DataQualityIssue.created_at.desc(), DataQualityIssue.id.asc())
            .limit(20)
        )
    )


def _write_data_quality_block_audit(
    db: Session,
    *,
    order_plan: OrderPlan,
    action: str,
    message: str,
    data_quality_issues: list[DataQualityIssue],
    details: dict[str, object] | None = None,
) -> None:
    write_audit(
        db,
        action=action,
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message=message,
        details={
            "portfolio_id": order_plan.portfolio_id,
            "reason": "data_quality_issue",
            "issue_ids": [issue.id for issue in data_quality_issues],
            "issue_types": sorted({issue.issue_type for issue in data_quality_issues}),
            **(details or {}),
        },
    )
    db.flush()


def reject_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    reason: str,
) -> OrderPlan:
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise OrderPlanValidationError("拒绝原因不能为空。")

    order_plan.status = transition_order_plan(order_plan.status, "rejected")
    order_plan.rejected_at = now_china()
    write_audit(
        db,
        action="orders.plan_reject",
        entity_type="order_plan",
        entity_id=order_plan.id,
        user_id=order_plan.user_id,
        message="订单草稿已拒绝。",
        details={
            "portfolio_id": order_plan.portfolio_id,
            "reason": normalized_reason,
        },
    )
    db.flush()
    db.refresh(order_plan)
    return order_plan


def submit_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    account_id: str,
    idempotency_key: str,
    broker_type: str = "simulated",
    environment: str = "sandbox",
    adapter: BrokerAdapter | None = None,
    settings: Settings | None = None,
) -> Order:
    normalized_idempotency_key = idempotency_key.strip()
    if not normalized_idempotency_key:
        raise OrderApprovalError("订单提交幂等键不能为空。")

    existing_order = db.scalar(
        select(Order).where(
            Order.user_id == order_plan.user_id,
            Order.idempotency_key == normalized_idempotency_key,
        )
    )
    if existing_order is not None:
        return existing_order
    if order_plan.status != "approved":
        raise OrderApprovalError("订单草稿必须先批准才能提交。")
    account = db.get(Account, account_id)
    if account is None or account.portfolio_id != order_plan.portfolio_id:
        raise ValueError("未找到组合账户。")
    client_order_id = f"{broker_type}-{normalized_idempotency_key}"

    data_quality_issues = _list_open_data_quality_issues_for_plan(db, order_plan=order_plan)
    if data_quality_issues:
        _write_data_quality_block_audit(
            db,
            order_plan=order_plan,
            action="orders.submit_blocked",
            message="订单提交被数据质量问题阻断。",
            data_quality_issues=data_quality_issues,
            details={
                "broker_type": broker_type,
                "environment": environment,
                "idempotency_key": normalized_idempotency_key,
            },
        )
        raise OrderApprovalError("订单提交被数据质量问题阻断。")

    decision = check_broker_submit_safety(
        db,
        user_id=order_plan.user_id,
        portfolio_id=order_plan.portfolio_id,
        broker_type=broker_type,
        environment=environment,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        quantity=order_plan.quantity,
        price=order_plan.limit_price,
        settings=settings,
    )
    if decision.status == "BLOCK":
        write_audit(
            db,
            action="orders.submit_blocked",
            entity_type="order_plan",
            entity_id=order_plan.id,
            user_id=order_plan.user_id,
            message="订单提交被券商安全门阻断。",
            details={
                "portfolio_id": order_plan.portfolio_id,
                "broker_type": broker_type,
                "environment": environment,
                "idempotency_key": normalized_idempotency_key,
                "rule_codes": decision.rule_codes,
                "evidence": decision.evidence,
            },
        )
        db.flush()
        raise OrderApprovalError("订单提交被券商安全门阻断。")

    if broker_type != "simulated":
        active_adapter = adapter or _default_broker_adapter(broker_type, environment)
        broker_result = active_adapter.submit_order(
            BrokerOrderRequest(
                user_id=order_plan.user_id,
                portfolio_id=order_plan.portfolio_id,
                account_id=account.id,
                order_id=order_plan.id,
                broker_type=broker_type,
                environment=environment,
                client_order_id=client_order_id,
                market=order_plan.market,
                symbol=order_plan.symbol,
                side=order_plan.side,
                order_type=order_plan.order_type,
                quantity=order_plan.quantity,
                limit_price=order_plan.limit_price,
                currency=account.currency,
            )
        )
        if broker_result.status != "accepted":
            raise OrderApprovalError("券商适配器未接受订单提交。")

    order_plan.status = transition_order_plan(order_plan.status, "submitted")
    order_plan.submitted_at = now_china()
    order = Order(
        user_id=order_plan.user_id,
        portfolio_id=order_plan.portfolio_id,
        account=account,
        order_plan=order_plan,
        broker_type=broker_type,
        client_order_id=client_order_id,
        idempotency_key=normalized_idempotency_key,
        market=order_plan.market,
        symbol=order_plan.symbol,
        side=order_plan.side,
        order_type=order_plan.order_type,
        quantity=order_plan.quantity,
        limit_price=order_plan.limit_price,
        status="pending_submit",
    )
    order.status = transition_order(order.status, "submitted")
    order.submitted_at = order_plan.submitted_at
    db.add(order)
    db.flush()
    write_audit(
        db,
        action="orders.submit",
        entity_type="order",
        entity_id=order.id,
        user_id=order.user_id,
        message="订单已提交至券商适配器。",
        details={
            "order_plan_id": order_plan.id,
            "portfolio_id": order_plan.portfolio_id,
            "broker_type": broker_type,
            "environment": environment,
            "idempotency_key": normalized_idempotency_key,
        },
    )
    db.flush()
    db.refresh(order)
    return order


def _default_broker_adapter(broker_type: str, environment: str) -> BrokerAdapter:
    if broker_type == "paper":
        return PaperBrokerAdapter(environment=environment)
    raise OrderApprovalError("未配置可用券商适配器。")


def simulate_fill_order(
    db: Session,
    *,
    order: Order,
    broker: SimulatedFillAdapter | None = None,
) -> Trade:
    if order.status not in {"submitted", "partially_filled"}:
        raise ValueError("只有已提交订单可以模拟成交。")
    if order.broker_type != "simulated":
        raise ValueError("只有模拟券商订单可以使用模拟成交。")
    active_broker = broker or SimulatedBrokerAdapter()
    fill = active_broker.simulate_fill(order)
    trade = Trade(
        user_id=order.user_id,
        portfolio_id=order.portfolio_id,
        account=order.account,
        order=order,
        broker_type=fill.broker_type,
        execution_id=fill.execution_id,
        market=order.market,
        symbol=order.symbol,
        side=order.side,
        quantity=fill.quantity,
        price=fill.price,
        amount=fill.amount,
        fee=fill.fee,
        currency=fill.currency,
        traded_at=fill.traded_at,
    )
    validate_trade_position(db, order=order, trade=trade)
    validate_trade_cash(order=order, trade=trade)
    db.add(trade)
    apply_trade_to_account(db, order=order, trade=trade)
    apply_trade_to_position(db, order=order, trade=trade)
    order.status = transition_order(order.status, "filled")
    order.filled_at = fill.traded_at
    order.order_plan.status = transition_order_plan(order.order_plan.status, "filled")
    db.flush()
    write_audit(
        db,
        action="orders.simulated_fill",
        entity_type="order",
        entity_id=order.id,
        user_id=order.user_id,
        message="订单已模拟成交。",
        details={
            "trade_id": trade.id,
            "portfolio_id": order.portfolio_id,
            "execution_id": fill.execution_id,
        },
    )
    db.flush()
    db.refresh(trade)
    db.refresh(order)
    return trade


def apply_trade_to_account(db: Session, *, order: Order, trade: Trade) -> CashMovement:
    return record_cash_movement(
        db,
        account=order.account,
        movement_date=trade.traded_at.date(),
        amount=calculate_trade_cash_delta(trade),
        currency=trade.currency,
        movement_type="trade",
        reference_type="order",
        reference_id=order.id,
        note="模拟成交入账。",
    )


def validate_trade_cash(*, order: Order, trade: Trade) -> None:
    validate_cash_movement(
        order.account,
        amount=calculate_trade_cash_delta(trade),
        currency=trade.currency,
    )


def calculate_trade_cash_delta(trade: Trade) -> Decimal:
    return trade.amount - trade.fee if trade.side == "sell" else -(trade.amount + trade.fee)


def validate_trade_position(db: Session, *, order: Order, trade: Trade) -> None:
    if trade.side != "sell":
        return

    position = find_order_position(db, order=order)
    if position is None:
        raise ValueError("未找到可卖持仓。")
    if trade.quantity > position.quantity:
        raise ValueError("成交数量超过持仓数量。")


def find_order_position(db: Session, *, order: Order) -> Position | None:
    return db.scalar(
        select(Position).where(
            Position.account_id == order.account_id,
            Position.market == order.market,
            Position.symbol == order.symbol,
        )
    )


def apply_trade_to_position(db: Session, *, order: Order, trade: Trade) -> Position:
    position = find_order_position(db, order=order)
    if position is None:
        if trade.side == "sell":
            raise ValueError("未找到可卖持仓。")
        position = Position(
            portfolio_id=order.portfolio_id,
            account=order.account,
            market=order.market,
            symbol=order.symbol,
            quantity=Decimal("0"),
            available_quantity=Decimal("0"),
            average_cost=trade.price,
            last_price=trade.price,
            market_value=Decimal("0"),
        )
        db.add(position)

    if trade.side == "buy":
        total_cost = position.average_cost * position.quantity + trade.amount
        position.quantity += trade.quantity
        position.available_quantity += trade.quantity
        position.average_cost = total_cost / position.quantity
    else:
        if trade.quantity > position.quantity:
            raise ValueError("成交数量超过持仓数量。")
        position.quantity -= trade.quantity
        position.available_quantity = max(
            Decimal("0"),
            position.available_quantity - trade.quantity,
        )

    position.last_price = trade.price
    position.market_value = position.quantity * trade.price
    return position
