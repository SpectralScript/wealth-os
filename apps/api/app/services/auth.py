from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.core.time import now_china
from app.models.auth import AuditLog, LoginSession, Role, User
from app.models.watchlist import DEFAULT_WATCHLIST_NAME, Watchlist
from app.schemas.auth import RegisterRequest, TokenResponse, UserRead

DEFAULT_ROLES = {
    "admin": "Administrator",
    "operator": "Data Operator",
    "trader": "Trader",
    "researcher": "Researcher",
    "viewer": "Viewer",
}

ROLE_DISPLAY_NAMES = {
    "admin": "管理员",
    "operator": "数据运维人员",
    "trader": "交易员",
    "researcher": "研究员",
    "viewer": "只读用户",
}


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def ensure_roles(db: Session) -> dict[str, Role]:
    roles: dict[str, Role] = {}
    for code, name in DEFAULT_ROLES.items():
        role = db.scalar(select(Role).where(Role.code == code))
        if role is None:
            role = Role(code=code, name=name)
            db.add(role)
        roles[code] = role
    db.flush()
    return roles


def user_to_read(user: User) -> UserRead:
    sorted_roles = sorted(user.roles, key=lambda role: role.code)
    return UserRead(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_active=user.is_active,
        roles=[role.code for role in sorted_roles],
        role_names=[ROLE_DISPLAY_NAMES.get(role.code, role.name) for role in sorted_roles],
    )


def write_audit(
    db: Session,
    action: str,
    entity_type: str,
    message: str,
    user_id: str | None = None,
    entity_id: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            message=message,
            details=details or {},
        )
    )


def register_user(db: Session, payload: RegisterRequest) -> User:
    roles = ensure_roles(db)
    existing_user_count = db.scalar(select(func.count()).select_from(User)) or 0
    assigned_role = roles["admin"] if existing_user_count == 0 else roles["viewer"]
    user = User(
        email=normalize_email(str(payload.email)),
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        roles=[assigned_role],
        watchlists=[Watchlist(name=DEFAULT_WATCHLIST_NAME)],
    )
    db.add(user)
    db.flush()
    write_audit(
        db,
        action="auth.register",
        entity_type="user",
        entity_id=user.id,
        user_id=user.id,
        message="用户已注册。",
    )
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = get_user_by_email(db, email)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def issue_token_pair(
    db: Session,
    user: User,
    session: LoginSession | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> TokenResponse:
    settings = get_settings()
    refresh_token = create_refresh_token()
    refresh_hash = hash_refresh_token(refresh_token)
    expires_at = now_china() + timedelta(days=settings.refresh_token_expire_days)

    if session is None:
        session = LoginSession(
            user_id=user.id,
            refresh_token_hash=refresh_hash,
            refresh_token_hint=refresh_token[-8:],
            user_agent=user_agent[:255] if user_agent else None,
            ip_address=ip_address[:64] if ip_address else None,
            expires_at=expires_at,
        )
        db.add(session)
    else:
        session.refresh_token_hash = refresh_hash
        session.refresh_token_hint = refresh_token[-8:]
        session.expires_at = expires_at
        session.last_used_at = now_china()

    db.flush()
    access_token = create_access_token(user.id, user.email)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user_to_read(user),
    )


def get_active_session_by_refresh_token(db: Session, refresh_token: str) -> LoginSession | None:
    token_hash = hash_refresh_token(refresh_token)
    session = db.scalar(select(LoginSession).where(LoginSession.refresh_token_hash == token_hash))
    if session is None or not session.is_active:
        return None
    return session


def rotate_refresh_token(db: Session, refresh_token: str) -> TokenResponse | None:
    session = get_active_session_by_refresh_token(db, refresh_token)
    if session is None:
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    write_audit(
        db,
        action="auth.refresh",
        entity_type="login_session",
        entity_id=session.id,
        user_id=user.id,
        message="刷新令牌已轮换。",
    )
    return issue_token_pair(db, user, session)


def revoke_refresh_session(db: Session, refresh_token: str, user_id: str) -> bool:
    session = get_active_session_by_refresh_token(db, refresh_token)
    if session is None or session.user_id != user_id:
        return False
    session.revoked_at = now_china()
    write_audit(
        db,
        action="auth.logout",
        entity_type="login_session",
        entity_id=session.id,
        user_id=user_id,
        message="用户退出登录，会话已撤销。",
    )
    return True


def revoke_session_by_id(db: Session, session_id: str, user_id: str) -> bool:
    session = db.get(LoginSession, session_id)
    if session is None or session.user_id != user_id:
        return False
    session.revoked_at = now_china()
    write_audit(
        db,
        action="auth.session_revoke",
        entity_type="login_session",
        entity_id=session.id,
        user_id=user_id,
        message="登录会话已撤销。",
    )
    return True
