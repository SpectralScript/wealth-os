from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import now_china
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


def query_settings_overview(
    db: Session,
    *,
    current_user: User,
) -> SettingsOverviewRead:
    accounts = list_settings_accounts(db, current_user.id)
    broker_status = build_broker_status(db, user_id=current_user.id)
    sessions = list_login_sessions(db, current_user.id)
    system_status = build_system_status(get_settings(), db)
    system_issue_count = count_system_issues(system_status)
    findings = []
    if system_issue_count:
        findings.append(f"当前有 {system_issue_count} 个系统组件需要关注。")
    if broker_status.emergency_stop_active:
        findings.append("交易紧急停止已启用。")
    if not broker_status.live_trading_enabled:
        findings.append("有限实盘交易尚未开放。")
    return SettingsOverviewRead(
        cache_key=f"settings-overview:v1:{current_user.id}",
        as_of=now_china(),
        findings=findings,
        user=user_to_read(current_user),
        summary=SettingsSummaryRead(
            active_account_count=len(accounts),
            broker_connection_count=len(broker_status.connections),
            active_session_count=sum(1 for session in sessions if session.is_active),
            system_issue_count=system_issue_count,
            emergency_stop_active=broker_status.emergency_stop_active,
            live_trading_enabled=broker_status.live_trading_enabled,
        ),
        accounts=accounts,
        broker_status=broker_status,
        sessions=[session_to_read(session) for session in sessions],
        system_status=system_status,
    )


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
