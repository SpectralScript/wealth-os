from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import OrderPlan
from app.orders.state_machine import transition_order_plan
from app.services.auth import write_audit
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
    order_plan.approved_at = datetime.now(UTC)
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
    order_plan.rejected_at = datetime.now(UTC)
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
