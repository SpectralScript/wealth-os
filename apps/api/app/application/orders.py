from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import BrokerOrderEvent, Order, OrderPlan, Portfolio
from app.orders.state_machine import InvalidOrderStateTransition
from app.schemas.broker import BrokerOrderEventCreate, BrokerOrderEventRead
from app.schemas.order import (
    OrderCancelRequest,
    OrderPlanApproveRequest,
    OrderPlanCreate,
    OrderPlanRead,
    OrderPlanRejectRequest,
    OrderPlanRiskCheckRequest,
    OrderRead,
    SimulatedFillRequest,
    TradeRead,
)
from app.services.broker_events import BrokerEventError, ingest_broker_order_event
from app.services.orders import (
    MarketSubmissionBlocked,
    OrderApprovalError,
    OrderPlanValidationError,
    approve_order_plan,
    cancel_order,
    create_order_plan,
    list_order_plans,
    list_orders,
    list_trades,
    reject_order_plan,
    run_order_plan_risk_check,
    simulate_fill_order,
    submit_order_plan,
    write_market_submission_block_audits,
)

__all__ = [
    "BrokerEventError",
    "InvalidOrderStateTransition",
    "MarketSubmissionBlocked",
    "OrderApprovalError",
    "OrderNotFoundError",
    "OrderPlanNotFoundError",
    "OrderPlanValidationError",
]


class OrderPlanNotFoundError(LookupError):
    """订单草稿不存在或不属于当前用户。"""


class OrderNotFoundError(LookupError):
    """订单不存在或不属于当前用户。"""


def query_orders(
    db: Session,
    *,
    user_id: str,
    limit: int,
    offset: int,
) -> list[OrderRead]:
    return [
        OrderRead.model_validate(order)
        for order in list_orders(db, user_id=user_id, limit=limit, offset=offset)
    ]


def query_trades(
    db: Session,
    *,
    user_id: str,
    trade_id: str | None,
    limit: int,
    offset: int,
) -> list[TradeRead]:
    return [
        TradeRead.model_validate(trade)
        for trade in list_trades(
            db,
            user_id=user_id,
            trade_id=trade_id,
            limit=limit,
            offset=offset,
        )
    ]


def query_order_plans(
    db: Session,
    *,
    user_id: str,
    limit: int,
    offset: int,
) -> list[OrderPlanRead]:
    return [
        OrderPlanRead.model_validate(plan)
        for plan in list_order_plans(db, user_id=user_id, limit=limit, offset=offset)
    ]


def create_order_plan_use_case(
    db: Session,
    *,
    user_id: str,
    payload: OrderPlanCreate,
) -> OrderPlanRead:
    order_plan = create_order_plan(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        source_type=payload.source_type,
        source_id=payload.source_id,
        market=payload.market,
        symbol=payload.symbol,
        side=payload.side,
        order_type=payload.order_type,
        quantity=payload.quantity,
        limit_price=payload.limit_price,
    )
    db.commit()
    db.refresh(order_plan)
    return OrderPlanRead.model_validate(order_plan)


def check_order_plan_risk_use_case(
    db: Session,
    *,
    user_id: str,
    plan_id: str,
    payload: OrderPlanRiskCheckRequest,
) -> OrderPlanRead:
    order_plan = require_order_plan(db, user_id=user_id, plan_id=plan_id)
    run_order_plan_risk_check(
        db,
        order_plan=order_plan,
        trade_date=payload.trade_date,
        dataset_snapshot_id=payload.dataset_snapshot_id,
    )
    db.commit()
    db.refresh(order_plan)
    return OrderPlanRead.model_validate(order_plan)


def approve_order_plan_use_case(
    db: Session,
    *,
    user_id: str,
    plan_id: str,
    payload: OrderPlanApproveRequest,
) -> OrderRead:
    if payload.broker_type != "simulated" or payload.environment != "sandbox":
        raise OrderApprovalError("WealthOS 只允许 simulated/sandbox 订单模拟。")
    order_plan = require_order_plan(db, user_id=user_id, plan_id=plan_id)
    try:
        approve_order_plan(
            db,
            order_plan=order_plan,
            warn_reason=payload.warn_reason,
            broker_type=payload.broker_type,
            environment=payload.environment,
        )
        order = submit_order_plan(
            db,
            order_plan=order_plan,
            account_id=payload.account_id,
            idempotency_key=payload.idempotency_key,
            broker_type=payload.broker_type,
            environment=payload.environment,
        )
    except MarketSubmissionBlocked as exc:
        db.rollback()
        order_plan = require_order_plan(db, user_id=user_id, plan_id=plan_id)
        write_market_submission_block_audits(
            db,
            order_plan=order_plan,
            decision=exc.decision,
        )
        db.commit()
        raise
    db.commit()
    db.refresh(order)
    return OrderRead.model_validate(order)


def reject_order_plan_use_case(
    db: Session,
    *,
    user_id: str,
    plan_id: str,
    payload: OrderPlanRejectRequest,
) -> OrderPlanRead:
    order_plan = require_order_plan(db, user_id=user_id, plan_id=plan_id)
    reject_order_plan(db, order_plan=order_plan, reason=payload.reason)
    db.commit()
    db.refresh(order_plan)
    return OrderPlanRead.model_validate(order_plan)


def simulate_order_fill_use_case(
    db: Session,
    *,
    user_id: str,
    order_id: str,
    payload: SimulatedFillRequest | None,
) -> TradeRead:
    order = require_order(db, user_id=user_id, order_id=order_id)
    trade = simulate_fill_order(
        db,
        order=order,
        fill_quantity=payload.quantity if payload is not None else None,
    )
    db.commit()
    db.refresh(trade)
    return TradeRead.model_validate(trade)


def query_order_broker_events(
    db: Session,
    *,
    user_id: str,
    order_id: str,
) -> list[BrokerOrderEventRead]:
    order = require_order(db, user_id=user_id, order_id=order_id)
    events = db.scalars(
        select(BrokerOrderEvent)
        .where(BrokerOrderEvent.order_id == order.id)
        .order_by(
            BrokerOrderEvent.occurred_at.asc(),
            BrokerOrderEvent.created_at.asc(),
        )
    )
    return [BrokerOrderEventRead.model_validate(event) for event in events]


def ingest_order_broker_event_use_case(
    db: Session,
    *,
    user_id: str,
    order_id: str,
    payload: BrokerOrderEventCreate,
) -> BrokerOrderEventRead:
    order = require_order(db, user_id=user_id, order_id=order_id)
    event = ingest_broker_order_event(db, order=order, payload=payload)
    db.commit()
    db.refresh(event)
    return BrokerOrderEventRead.model_validate(event)


def cancel_order_use_case(
    db: Session,
    *,
    user_id: str,
    order_id: str,
    payload: OrderCancelRequest,
) -> OrderRead:
    order = require_order(db, user_id=user_id, order_id=order_id)
    if order.broker_type != "simulated":
        raise OrderPlanValidationError("WealthOS 不提供券商撤单；只能撤销 simulated 订单。")
    cancel_order(db, order=order, reason=payload.reason)
    db.commit()
    db.refresh(order)
    return OrderRead.model_validate(order)


def require_order_plan(db: Session, *, user_id: str, plan_id: str) -> OrderPlan:
    order_plan = db.scalar(
        select(OrderPlan)
        .join(Portfolio, Portfolio.id == OrderPlan.portfolio_id)
        .where(OrderPlan.id == plan_id, Portfolio.user_id == user_id)
    )
    if order_plan is None:
        raise OrderPlanNotFoundError(plan_id)
    return order_plan


def require_order(db: Session, *, user_id: str, order_id: str) -> Order:
    order = db.scalar(
        select(Order)
        .join(Portfolio, Portfolio.id == Order.portfolio_id)
        .where(Order.id == order_id, Portfolio.user_id == user_id)
    )
    if order is None:
        raise OrderNotFoundError(order_id)
    return order
