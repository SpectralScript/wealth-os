from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.settings_overview import query_settings_overview
from app.db.session import get_db
from app.models import User
from app.schemas.settings import SettingsOverviewRead

router = APIRouter(prefix="/settings", tags=["settings"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/overview",
    response_model=SettingsOverviewRead,
    summary="获取设置中心概览",
    description="聚合当前用户、投资账户、会话和系统运行状态。连接能力由独立 Connection 契约承接。",
)
def get_settings_overview(current_user: CurrentUser, db: DbSession) -> SettingsOverviewRead:
    return query_settings_overview(db, current_user=current_user)
