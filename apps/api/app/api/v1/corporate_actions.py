from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.corporate_actions import (
    CorporateActionProcessingError,
    InstrumentLifecycleError,
    create_symbol_change_use_case,
    create_terminal_cash_settlement_use_case,
    process_corporate_actions_use_case,
    process_instrument_lifecycle_events_use_case,
    query_corporate_action_entitlements,
    query_instrument_lifecycle_events,
    resolve_broker_settlement_use_case,
)
from app.db.session import get_db
from app.models import User
from app.schemas.corporate_action import (
    CorporateActionBrokerSettlementRead,
    CorporateActionBrokerSettlementResolve,
    CorporateActionEntitlementRead,
    CorporateActionProcessRequest,
    CorporateActionSymbolChangeCreate,
    CorporateActionTerminalSettlementCreate,
    InstrumentLifecycleEventApplicationRead,
    InstrumentLifecycleProcessRequest,
)
from app.schemas.market import CorporateActionRead

router = APIRouter(tags=["corporate-actions"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def _require_admin(current_user: User, *, message: str) -> None:
    if "admin" not in {role.code for role in current_user.roles}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)


@router.post(
    "/corporate-actions/symbol-changes",
    response_model=InstrumentLifecycleEventApplicationRead,
    summary="登记权威证券代码变更",
    description=(
        "登记带权威原文的代码变更。到期事件会立即尝试应用；"
        "若存在活动券商订单则保持阻断，绝不静默改写订单证券身份。"
    ),
)
def create_symbol_change(
    payload: CorporateActionSymbolChangeCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> InstrumentLifecycleEventApplicationRead:
    _require_admin(current_user, message="只有管理员可以登记影响全局证券主数据的代码变更。")
    try:
        return create_symbol_change_use_case(db, user_id=current_user.id, payload=payload)
    except InstrumentLifecycleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/corporate-actions/instrument-lifecycle-events",
    response_model=list[InstrumentLifecycleEventApplicationRead],
    summary="列出证券身份事件应用状态",
)
def get_instrument_lifecycle_events(
    current_user: CurrentUser,
    db: DbSession,
    lifecycle_status: Annotated[
        str | None,
        Query(alias="status", pattern="^(scheduled|blocked|applied)$"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[InstrumentLifecycleEventApplicationRead]:
    _require_admin(current_user, message="只有管理员可以查看全局证券身份事件。")
    return query_instrument_lifecycle_events(
        db,
        lifecycle_status=lifecycle_status,
        limit=limit,
    )


@router.post(
    "/corporate-actions/instrument-lifecycle-events/process",
    response_model=list[InstrumentLifecycleEventApplicationRead],
    summary="处理到期证券身份事件",
)
def process_instrument_lifecycle_events(
    payload: InstrumentLifecycleProcessRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> list[InstrumentLifecycleEventApplicationRead]:
    _require_admin(current_user, message="只有管理员可以重试全局证券身份事件。")
    return process_instrument_lifecycle_events_use_case(
        db,
        user_id=current_user.id,
        payload=payload,
    )


@router.post(
    "/corporate-actions/terminal-cash-settlements",
    response_model=CorporateActionRead,
    summary="登记证券终止现金结算",
    description=(
        "依据带时区发布时间、文件编号和 HTTPS 原文链接的权威条款，"
        "登记现金并购、强制赎回或退市现金结算。登记本身不改动持仓。"
    ),
)
def create_terminal_cash_settlement(
    payload: CorporateActionTerminalSettlementCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> CorporateActionRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有登记证券终止结算条款的权限。",
        )
    try:
        return create_terminal_cash_settlement_use_case(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except CorporateActionProcessingError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get(
    "/portfolios/{portfolio_id}/corporate-actions/entitlements",
    response_model=list[CorporateActionEntitlementRead],
    summary="列出组合公司行动权益",
    description="返回按登记日冻结的现金、股份应收及其内部或券商处理状态。",
)
def get_corporate_action_entitlements(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
    account_id: str | None = None,
    status: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[CorporateActionEntitlementRead]:
    return query_corporate_action_entitlements(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        account_id=account_id,
        status=status,
        limit=limit,
    )


@router.post(
    "/portfolios/{portfolio_id}/corporate-actions/process",
    response_model=list[CorporateActionEntitlementRead],
    summary="处理组合公司行动",
    description="按登记日账本生成权益；模拟账户可幂等结算，券商账户只生成预期并等待外部对账。",
)
def process_corporate_actions(
    portfolio_id: str,
    payload: CorporateActionProcessRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> list[CorporateActionEntitlementRead]:
    return process_corporate_actions_use_case(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        payload=payload,
    )


@router.post(
    "/corporate-actions/broker-settlements/{settlement_id}/resolve",
    response_model=CorporateActionBrokerSettlementRead,
    summary="处置券商公司行动结算差异",
    description=(
        "接受券商实际结果或保留券商更正待办；人工接受不会解除账户级安全阻断，"
        "仍需完整券商快照对账通过。"
    ),
)
def resolve_corporate_action_broker_settlement(
    settlement_id: str,
    payload: CorporateActionBrokerSettlementResolve,
    current_user: CurrentUser,
    db: DbSession,
) -> CorporateActionBrokerSettlementRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有处置券商公司行动差异的权限。",
        )
    try:
        return resolve_broker_settlement_use_case(
            db,
            user_id=current_user.id,
            settlement_id=settlement_id,
            payload=payload,
        )
    except CorporateActionProcessingError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
