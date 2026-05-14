from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.auth import LoginSession, User
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    SessionRead,
    TokenResponse,
    UserRead,
)
from app.services.auth import (
    authenticate_user,
    get_user_by_email,
    issue_token_pair,
    register_user,
    revoke_refresh_session,
    revoke_session_by_id,
    rotate_refresh_token,
    user_to_read,
    write_audit,
)

router = APIRouter(prefix="/auth", tags=["auth"])
bearer_scheme = HTTPBearer()


def get_client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的访问令牌。",
        ) from exc

    user_id = payload.get("sub")
    if not isinstance(user_id, str):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的访问令牌。")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的访问令牌。")
    return user


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register user",
    description=(
        "Create a local user account, assign the first user the admin role, and issue tokens."
    ),
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    if get_user_by_email(db, str(payload.email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该邮箱已注册。",
        )
    user = register_user(db, payload)
    tokens = issue_token_pair(
        db,
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=get_client_ip(request),
    )
    write_audit(
        db,
        action="auth.login",
        entity_type="login_session",
        user_id=user.id,
        message="用户注册后自动登录。",
    )
    db.commit()
    return tokens


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login user",
    description="Authenticate with email and password, issue tokens, and record device metadata.",
)
def login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    user = authenticate_user(db, str(payload.email), payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="邮箱或密码不正确。",
        )
    tokens = issue_token_pair(
        db,
        user,
        user_agent=request.headers.get("user-agent"),
        ip_address=get_client_ip(request),
    )
    write_audit(
        db,
        action="auth.login",
        entity_type="login_session",
        user_id=user.id,
        message="用户登录。",
    )
    db.commit()
    return tokens


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh session token",
    description="Rotate a valid refresh token and return a new access token and refresh token.",
)
def refresh(payload: RefreshRequest, db: Annotated[Session, Depends(get_db)]) -> TokenResponse:
    tokens = rotate_refresh_token(db, payload.refresh_token)
    if tokens is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="无效的刷新令牌。",
        )
    db.commit()
    return tokens


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Logout user",
    description="Revoke the login session associated with the submitted refresh token.",
)
def logout(
    payload: LogoutRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> LogoutResponse:
    revoked = revoke_refresh_session(db, payload.refresh_token, current_user.id)
    db.commit()
    message = "已退出登录。" if revoked else "未找到可撤销的登录会话。"
    return LogoutResponse(revoked=revoked, message=message)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Get current user",
    description="Return the current user profile and role codes for a valid access token.",
)
def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserRead:
    return user_to_read(current_user)


@router.get(
    "/sessions",
    response_model=list[SessionRead],
    summary="List login sessions",
    description="Return refresh-token login sessions for the current user.",
)
def sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[LoginSession]:
    return list(
        db.scalars(
            select(LoginSession)
            .where(LoginSession.user_id == current_user.id)
            .order_by(LoginSession.created_at.desc())
        )
    )


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke login session",
    description="Revoke one login session owned by the current user.",
)
def delete_session(
    session_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    if not revoke_session_by_id(db, session_id, current_user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该登录会话。")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
