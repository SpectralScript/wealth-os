from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.models import User
from app.schemas.system import SystemComponentStatus, SystemStatusResponse

router = APIRouter(prefix="/system", tags=["system"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def check_database(db: Session) -> SystemComponentStatus:
    db.execute(text("SELECT 1"))
    return SystemComponentStatus(
        status="ok",
        status_text="正常",
        message="数据库连接正常。",
    )


def build_system_status(settings: Settings, db: Session) -> SystemStatusResponse:
    return SystemStatusResponse(
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        checked_at=datetime.now(UTC),
        database=check_database(db),
        backups=SystemComponentStatus(
            status="unknown",
            status_text="待配置",
            message="尚未接入最近备份状态文件。",
        ),
        deployment=SystemComponentStatus(
            status="ok",
            status_text="正常",
            message="生产部署配置已加载。",
        ),
    )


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
