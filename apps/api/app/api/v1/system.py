from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User
from app.schemas.system import SystemStatusResponse
from app.services.system_status import build_system_status

router = APIRouter(prefix="/system", tags=["system"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]

@router.get(
    "/status",
    response_model=SystemStatusResponse,
    summary="获取系统状态",
    description="返回当前部署环境、数据库、备份和部署状态，需要认证。",
)
def get_system_status(
    _current_user: CurrentUser,
    db: DbSession,
) -> SystemStatusResponse:
    return build_system_status(get_settings(), db)
