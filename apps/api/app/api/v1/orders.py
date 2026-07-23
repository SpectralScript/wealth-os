from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.orders import (
    BrokerEventError,
    InvalidOrderStateTransition,
    MarketSubmissionBlocked,
    OrderApprovalError,
    OrderNotFoundError,
    OrderPlanNotFoundError,
    OrderPlanValidationError,
    approve_order_plan_use_case,
    cancel_order_use_case,
    check_order_plan_risk_use_case,
    create_order_plan_use_case,
    ingest_order_broker_event_use_case,
    query_order_broker_events,
    query_order_plans,
    query_orders,
    query_trades,
    reject_order_plan_use_case,
    simulate_order_fill_use_case,
)
from app.db.session import get_db
from app.models import User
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
) -> list[OrderRead]:
    return query_orders(db, user_id=current_user.id, limit=limit, offset=offset)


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
) -> list[TradeRead]:
    return query_trades(
        db,
        user_id=current_user.id,
        trade_id=trade_id,
        limit=limit,
        offset=offset,
    )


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
) -> list[OrderPlanRead]:
    return query_order_plans(db, user_id=current_user.id, limit=limit, offset=offset)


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
        return create_order_plan_use_case(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except OrderPlanValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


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
    try:
        return check_order_plan_risk_use_case(
            db,
            user_id=current_user.id,
            plan_id=plan_id,
            payload=payload,
        )
    except OrderPlanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到订单草稿。",
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
    try:
        return approve_order_plan_use_case(
            db,
            user_id=current_user.id,
            plan_id=plan_id,
            payload=payload,
        )
    except OrderPlanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到订单草稿。",
        ) from exc
    except MarketSubmissionBlocked as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (OrderApprovalError, InvalidOrderStateTransition, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
    try:
        return reject_order_plan_use_case(
            db,
            user_id=current_user.id,
            plan_id=plan_id,
            payload=payload,
        )
    except OrderPlanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到订单草稿。",
        ) from exc
    except (InvalidOrderStateTransition, OrderPlanValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
    try:
        return simulate_order_fill_use_case(
            db,
            user_id=current_user.id,
            order_id=order_id,
            payload=payload,
        )
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到订单。") from exc
    except (InvalidOrderStateTransition, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
) -> list[BrokerOrderEventRead]:
    try:
        return query_order_broker_events(db, user_id=current_user.id, order_id=order_id)
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到订单。") from exc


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
    try:
        return ingest_order_broker_event_use_case(
            db,
            user_id=current_user.id,
            order_id=order_id,
            payload=payload,
        )
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到订单。") from exc
    except (BrokerEventError, InvalidOrderStateTransition, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
    try:
        return cancel_order_use_case(
            db,
            user_id=current_user.id,
            order_id=order_id,
            payload=payload,
        )
    except OrderNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到订单。") from exc
    except (InvalidOrderStateTransition, OrderPlanValidationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
