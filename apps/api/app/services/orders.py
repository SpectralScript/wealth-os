from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import now_china
from app.models import Account, CashMovement, Order, OrderPlan, Position, Trade
from app.orders.broker import BrokerAdapter, BrokerOrderRequest, SimulatedFillAdapter
from app.orders.paper import PaperBrokerAdapter
from app.orders.simulated import SimulatedBrokerAdapter
from app.orders.state_machine import transition_order, transition_order_plan
from app.services.auth import write_audit
from app.services.broker_safety import check_broker_submit_safety
from app.services.portfolio import get_portfolio
from app.services.risk import execute_risk_check


class OrderApprovalError(ValueError):
    """Raised when an order plan cannot enter manual approval."""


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
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise ValueError("未找到组合。")
    estimated_amount = (limit_price or Decimal("0")) * quantity
    order_plan = OrderPlan(
        user_id=user_id,
        portfolio=portfolio,
        source_type=source_type,
        source_id=source_id,
        market=market,
        symbol=symbol,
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
    limit: int = 50,
    offset: int = 0,
) -> list[Trade]:
    return list(
        db.scalars(
            select(Trade)
            .where(Trade.user_id == user_id)
            .order_by(Trade.traded_at.desc())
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
) -> OrderPlan:
    if order_plan.risk_status == "BLOCK":
        raise OrderApprovalError("BLOCK 风控结果不允许批准订单草稿。")
    if order_plan.risk_status == "WARN" and not warn_reason:
        raise OrderApprovalError("WARN 风控结果批准前必须填写说明。")
    if order_plan.risk_status not in {"PASS", "WARN"}:
        raise OrderApprovalError("订单草稿必须先通过风控检查。")

    order_plan.status = transition_order_plan(order_plan.status, "approved")
    order_plan.warn_reason = warn_reason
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
            "warn_reason": warn_reason,
        },
    )
    db.flush()
    db.refresh(order_plan)
    return order_plan


def reject_order_plan(
    db: Session,
    *,
    order_plan: OrderPlan,
    reason: str,
) -> OrderPlan:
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
            "reason": reason,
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
    existing_order = db.scalar(
        select(Order).where(
            Order.user_id == order_plan.user_id,
            Order.idempotency_key == idempotency_key,
        )
    )
    if existing_order is not None:
        return existing_order
    if order_plan.status != "approved":
        raise OrderApprovalError("订单草稿必须先批准才能提交。")
    account = db.get(Account, account_id)
    if account is None or account.portfolio_id != order_plan.portfolio_id:
        raise ValueError("未找到组合账户。")
    client_order_id = f"{broker_type}-{idempotency_key}"

    if broker_type != "simulated":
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
                    "idempotency_key": idempotency_key,
                    "rule_codes": decision.rule_codes,
                    "evidence": decision.evidence,
                },
            )
            db.flush()
            raise OrderApprovalError("订单提交被券商安全门阻断。")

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
        idempotency_key=idempotency_key,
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
            "idempotency_key": idempotency_key,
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
    cash_delta = trade.amount - trade.fee if trade.side == "sell" else -(trade.amount + trade.fee)
    movement = CashMovement(
        account=order.account,
        movement_date=trade.traded_at.date(),
        amount=cash_delta,
        currency=trade.currency,
        movement_type="trade",
        reference_type="order",
        reference_id=order.id,
        note="模拟成交入账。",
    )
    order.account.cash_balance += cash_delta
    order.account.available_cash += cash_delta
    db.add(movement)
    return movement


def apply_trade_to_position(db: Session, *, order: Order, trade: Trade) -> Position:
    position = db.scalar(
        select(Position).where(
            Position.account_id == order.account_id,
            Position.market == order.market,
            Position.symbol == order.symbol,
        )
    )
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
