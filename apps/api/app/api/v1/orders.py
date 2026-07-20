from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import BrokerOrderEvent, Order, OrderPlan, Portfolio, Trade, User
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

router = APIRouter(prefix="/orders", tags=["orders"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get(
    "",
    response_model=list[OrderRead],
    summary="列出订单",
    description="返回当前用户的订单历史，按创建时间倒序排列。",
)
def get_orders(
    current_user: CurrentUser,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[Order]:
    return list_orders(db, user_id=current_user.id, limit=limit, offset=offset)


@router.get(
    "/trades",
    response_model=list[TradeRead],
    summary="列出成交",
    description="返回当前用户的成交历史，支持按成交 ID 精确筛选，默认按成交时间倒序排列。",
)
def get_trades(
    current_user: CurrentUser,
    db: DbSession,
    trade_id: Annotated[str | None, Query(alias="id")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[Trade]:
    return list_trades(db, user_id=current_user.id, trade_id=trade_id, limit=limit, offset=offset)


@router.get(
    "/plans",
    response_model=list[OrderPlanRead],
    summary="列出订单草稿",
    description="返回当前用户的订单草稿历史，按创建时间倒序排列。",
)
def get_order_plans(
    current_user: CurrentUser,
    db: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[OrderPlan]:
    return list_order_plans(db, user_id=current_user.id, limit=limit, offset=offset)


@router.post(
    "/plans",
    response_model=OrderPlanRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建订单草稿",
    description="创建当前用户组合下的限价单订单草稿，初始状态为待风控。",
)
def post_order_plan(
    payload: OrderPlanCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderPlanRead:
    try:
        order_plan = create_order_plan(
            db,
            user_id=current_user.id,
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
    except OrderPlanValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    db.commit()
    db.refresh(order_plan)
    return OrderPlanRead.model_validate(order_plan)


@router.post(
    "/plans/{plan_id}/risk-check",
    response_model=OrderPlanRead,
    summary="执行订单草稿风控",
    description="对订单草稿执行 M8 风控检查，并更新草稿风控状态。",
)
def post_order_plan_risk_check(
    plan_id: str,
    payload: OrderPlanRiskCheckRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderPlanRead:
    order_plan = require_order_plan(db, user_id=current_user.id, plan_id=plan_id)
    try:
        run_order_plan_risk_check(db, order_plan=order_plan, trade_date=payload.trade_date)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(order_plan)
    return OrderPlanRead.model_validate(order_plan)


@router.post(
    "/plans/{plan_id}/approve",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
    summary="批准订单草稿",
    description="人工批准订单草稿，并使用幂等键创建 simulated 或 paper 券商订单。",
)
def post_order_plan_approve(
    plan_id: str,
    payload: OrderPlanApproveRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderRead:
    order_plan = require_order_plan(db, user_id=current_user.id, plan_id=plan_id)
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
        order_plan = require_order_plan(
            db,
            user_id=current_user.id,
            plan_id=plan_id,
        )
        write_market_submission_block_audits(
            db,
            order_plan=order_plan,
            decision=exc.decision,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (OrderApprovalError, InvalidOrderStateTransition, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(order)
    return OrderRead.model_validate(order)


@router.post(
    "/plans/{plan_id}/reject",
    response_model=OrderPlanRead,
    summary="拒绝订单草稿",
    description="人工拒绝订单草稿并写入审计日志。",
)
def post_order_plan_reject(
    plan_id: str,
    payload: OrderPlanRejectRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderPlanRead:
    order_plan = require_order_plan(db, user_id=current_user.id, plan_id=plan_id)
    try:
        reject_order_plan(db, order_plan=order_plan, reason=payload.reason)
    except (InvalidOrderStateTransition, OrderPlanValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(order_plan)
    return OrderPlanRead.model_validate(order_plan)


@router.post(
    "/{order_id}/simulate-fill",
    response_model=TradeRead,
    status_code=status.HTTP_201_CREATED,
    summary="模拟成交订单",
    description="仅对 simulated 券商的已提交订单生成模拟成交，并更新现金和持仓。",
)
def post_order_simulate_fill(
    order_id: str,
    current_user: CurrentUser,
    db: DbSession,
    payload: SimulatedFillRequest | None = None,
) -> TradeRead:
    order = require_order(db, user_id=current_user.id, order_id=order_id)
    try:
        trade = simulate_fill_order(
            db,
            order=order,
            fill_quantity=payload.quantity if payload is not None else None,
        )
    except (InvalidOrderStateTransition, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(trade)
    return TradeRead.model_validate(trade)


@router.get(
    "/{order_id}/broker-events",
    response_model=list[BrokerOrderEventRead],
    summary="列出券商订单事件",
    description="按券商发生时间返回订单的不可变外部回报，用于执行追踪和对账。",
)
def get_order_broker_events(
    order_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[BrokerOrderEvent]:
    order = require_order(db, user_id=current_user.id, order_id=order_id)
    return list(
        db.scalars(
            select(BrokerOrderEvent)
            .where(BrokerOrderEvent.order_id == order.id)
            .order_by(
                BrokerOrderEvent.occurred_at.asc(),
                BrokerOrderEvent.created_at.asc(),
            )
        )
    )


@router.post(
    "/{order_id}/broker-events",
    response_model=BrokerOrderEventRead,
    status_code=status.HTTP_201_CREATED,
    summary="摄取券商订单事件",
    description=(
        "以 broker order ID、event ID 和 execution ID 幂等摄取 paper/实盘订单回报；"
        "成交、撤单和拒单只以券商事实推进内部账本。"
    ),
)
def post_order_broker_event(
    order_id: str,
    payload: BrokerOrderEventCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerOrderEventRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前用户无权摄取券商执行回报。",
        )
    order = require_order(db, user_id=current_user.id, order_id=order_id)
    try:
        event = ingest_broker_order_event(db, order=order, payload=payload)
    except (BrokerEventError, InvalidOrderStateTransition, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(event)
    return BrokerOrderEventRead.model_validate(event)


@router.post(
    "/{order_id}/cancel",
    response_model=OrderRead,
    summary="撤销或请求撤销活动订单",
    description=(
        "simulated 订单立即撤销并释放预占；paper/实盘订单只发送撤单请求，"
        "在券商最终回报到达前保持资源预占。"
    ),
)
def post_order_cancel(
    order_id: str,
    payload: OrderCancelRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> OrderRead:
    order = require_order(db, user_id=current_user.id, order_id=order_id)
    try:
        cancel_order(db, order=order, reason=payload.reason)
    except (InvalidOrderStateTransition, OrderPlanValidationError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到订单草稿。")
    return order_plan


def require_order(db: Session, *, user_id: str, order_id: str) -> Order:
    order = db.scalar(
        select(Order)
        .join(Portfolio, Portfolio.id == Order.portfolio_id)
        .where(Order.id == order_id, Portfolio.user_id == user_id)
    )
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到订单。")
    return order
