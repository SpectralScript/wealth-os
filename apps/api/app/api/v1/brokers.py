from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import BrokerConnection, BrokerSafetySwitch, Portfolio, User
from app.schemas.broker import (
    BrokerConnectionRead,
    BrokerSafetySwitchRead,
    BrokerSafetySwitchUpsert,
    BrokerStatusRead,
)
from app.services.auth import write_audit

router = APIRouter(prefix="/brokers", tags=["brokers"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/status",
    response_model=BrokerStatusRead,
    summary="查看券商状态",
    description="返回当前用户的券商连接、安全开关摘要和实盘写入开关状态。",
)
def get_broker_status(current_user: CurrentUser, db: DbSession) -> BrokerStatusRead:
    switches = _list_visible_safety_switches(db, user_id=current_user.id)
    connections = list(
        db.scalars(
            select(BrokerConnection)
            .where(BrokerConnection.user_id == current_user.id)
            .order_by(BrokerConnection.created_at.desc())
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


@router.get(
    "/safety-switches",
    response_model=list[BrokerSafetySwitchRead],
    summary="列出券商安全开关",
    description="返回当前用户可见的全局、组合和 adapter 安全开关。",
)
def get_broker_safety_switches(
    current_user: CurrentUser,
    db: DbSession,
) -> list[BrokerSafetySwitch]:
    return _list_visible_safety_switches(db, user_id=current_user.id)


@router.post(
    "/safety-switches",
    response_model=BrokerSafetySwitchRead,
    summary="更新券商安全开关",
    description="创建或更新全局、组合或 adapter 级别的安全开关，并写入审计日志。",
)
def post_broker_safety_switch(
    payload: BrokerSafetySwitchUpsert,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerSafetySwitchRead:
    _require_safety_switch_operator(current_user)
    portfolio = _require_portfolio_scope(db, user_id=current_user.id, payload=payload)
    safety_switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == payload.scope_type,
            BrokerSafetySwitch.scope_id == payload.scope_id,
            BrokerSafetySwitch.broker_type == payload.broker_type,
            BrokerSafetySwitch.environment == payload.environment,
            BrokerSafetySwitch.switch_code == payload.switch_code,
        )
    )
    now = datetime.now(UTC)
    if safety_switch is None:
        safety_switch = BrokerSafetySwitch(
            portfolio=portfolio,
            portfolio_id=portfolio.id if portfolio is not None else None,
            scope_type=payload.scope_type,
            scope_id=payload.scope_id,
            broker_type=payload.broker_type,
            environment=payload.environment,
            switch_code=payload.switch_code,
            is_active=payload.is_active,
            reason=payload.reason,
            activated_at=now if payload.is_active else None,
            deactivated_at=None if payload.is_active else now,
        )
        db.add(safety_switch)
    else:
        safety_switch.portfolio = portfolio
        safety_switch.portfolio_id = portfolio.id if portfolio is not None else None
        safety_switch.is_active = payload.is_active
        safety_switch.reason = payload.reason
        safety_switch.activated_at = now if payload.is_active else safety_switch.activated_at
        safety_switch.deactivated_at = None if payload.is_active else now

    db.flush()
    write_audit(
        db,
        action="broker.safety_switch_upsert",
        entity_type="broker_safety_switch",
        entity_id=safety_switch.id,
        user_id=current_user.id,
        message="券商安全开关已更新。",
        details={
            "scope_type": safety_switch.scope_type,
            "scope_id": safety_switch.scope_id,
            "broker_type": safety_switch.broker_type,
            "environment": safety_switch.environment,
            "switch_code": safety_switch.switch_code,
            "is_active": safety_switch.is_active,
            "reason": safety_switch.reason,
        },
    )
    db.commit()
    db.refresh(safety_switch)
    return BrokerSafetySwitchRead.model_validate(safety_switch)


def _require_safety_switch_operator(user: User) -> None:
    role_codes = {role.code for role in user.roles}
    if role_codes.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前用户无权更新券商安全开关。",
        )


def _list_visible_safety_switches(db: Session, *, user_id: str) -> list[BrokerSafetySwitch]:
    portfolio_ids = select(Portfolio.id).where(Portfolio.user_id == user_id)
    return list(
        db.scalars(
            select(BrokerSafetySwitch)
            .where(
                or_(
                    BrokerSafetySwitch.scope_type.in_(["global", "adapter"]),
                    BrokerSafetySwitch.portfolio_id.in_(portfolio_ids),
                )
            )
            .order_by(BrokerSafetySwitch.created_at.desc())
        )
    )


def _require_portfolio_scope(
    db: Session,
    *,
    user_id: str,
    payload: BrokerSafetySwitchUpsert,
) -> Portfolio | None:
    if payload.scope_type != "portfolio":
        return None
    portfolio_id = payload.portfolio_id or payload.scope_id
    portfolio = db.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
    )
    if portfolio is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到组合。")
    if payload.scope_id != portfolio.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="组合安全开关 scope 不匹配。",
        )
    return portfolio
