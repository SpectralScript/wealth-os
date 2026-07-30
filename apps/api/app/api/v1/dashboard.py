from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import DataDashboardReaderDependency
from app.api.v1.auth import get_current_user
from app.application.dashboard_projection import build_dashboard_projection
from app.db.session import get_db
from app.models import User
from app.schemas.dashboard import DashboardProjectionRead

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/overview",
    response_model=DashboardProjectionRead,
    summary="获取今日决策工作流投影",
    description=(
        "一次返回今日总览需要的数据、研究、交易、复盘和设置摘要，"
        "并由后端统一生成工作流状态、优先队列和恢复动作。"
    ),
)
def get_dashboard_overview(
    current_user: CurrentUser,
    db: DbSession,
    data_reader: DataDashboardReaderDependency,
) -> DashboardProjectionRead:
    return build_dashboard_projection(
        db,
        user_id=current_user.id,
        data_inputs=data_reader.read(),
    )
