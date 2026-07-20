from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import Account, LoginSession, Portfolio, User
from app.schemas.auth import SessionRead
from app.schemas.settings import (
    SettingsAccountRead,
    SettingsOverviewRead,
    SettingsSummaryRead,
)
from app.schemas.system import SystemStatusResponse
from app.services.auth import user_to_read
from app.services.broker_status import build_broker_status
from app.services.system_status import build_system_status

router = APIRouter(prefix="/settings", tags=["settings"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def list_settings_accounts(db: Session, user_id: str) -> list[SettingsAccountRead]:
    rows = db.execute(
        select(Account, Portfolio.name)
        .join(Portfolio, Account.portfolio_id == Portfolio.id)
        .where(Portfolio.user_id == user_id)
        .order_by(Portfolio.created_at.asc(), Account.created_at.asc())
    ).all()
    return [
        SettingsAccountRead(
            id=account.id,
            portfolio_id=account.portfolio_id,
            portfolio_name=portfolio_name,
            name=account.name,
            account_type=account.account_type,
            currency=account.currency,
            cash_balance=account.cash_balance,
            available_cash=account.available_cash,
            created_at=account.created_at,
            updated_at=account.updated_at,
        )
        for account, portfolio_name in rows
    ]


def list_login_sessions(db: Session, user_id: str) -> list[LoginSession]:
    return list(
        db.scalars(
            select(LoginSession)
            .where(LoginSession.user_id == user_id)
            .order_by(LoginSession.created_at.desc())
        )
    )


def session_to_read(session: LoginSession) -> SessionRead:
    return SessionRead(
        id=session.id,
        refresh_token_hint=session.refresh_token_hint,
        user_agent=session.user_agent,
        ip_address=session.ip_address,
        created_at=session.created_at,
        last_used_at=session.last_used_at,
        expires_at=session.expires_at,
        revoked_at=session.revoked_at,
    )


def count_system_issues(system_status: SystemStatusResponse) -> int:
    components = [
        system_status.database,
        system_status.backups,
        system_status.deployment,
        system_status.strategy_health_alerting,
    ]
    return sum(1 for component in components if component.status != "ok")


@router.get(
    "/overview",
    response_model=SettingsOverviewRead,
    summary="获取设置中心概览",
    description="聚合当前用户、投资账户、交易连接、会话和系统运行状态。",
)
def get_settings_overview(current_user: CurrentUser, db: DbSession) -> SettingsOverviewRead:
    accounts = list_settings_accounts(db, current_user.id)
    broker_status = build_broker_status(db, user_id=current_user.id)
    sessions = list_login_sessions(db, current_user.id)
    system_status = build_system_status(get_settings(), db)
    return SettingsOverviewRead(
        user=user_to_read(current_user),
        summary=SettingsSummaryRead(
            active_account_count=len(accounts),
            broker_connection_count=len(broker_status.connections),
            active_session_count=sum(1 for session in sessions if session.is_active),
            system_issue_count=count_system_issues(system_status),
            emergency_stop_active=broker_status.emergency_stop_active,
            live_trading_enabled=broker_status.live_trading_enabled,
        ),
        accounts=accounts,
        broker_status=broker_status,
        sessions=[session_to_read(session) for session in sessions],
        system_status=system_status,
    )
