from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.research_overview import build_research_overview
from app.db.session import get_db
from app.models import User
from app.schemas.research_overview import ResearchOverviewRead

router = APIRouter(prefix="/research", tags=["research"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/overview",
    response_model=ResearchOverviewRead,
    summary="获取研究中心概览",
    description="一次返回研究中心首屏所需的市场、标的、事件、策略、信号和验证摘要。",
)
def get_research_overview(
    current_user: CurrentUser,
    db: DbSession,
    highlighted_signal_id: Annotated[str | None, Query()] = None,
) -> ResearchOverviewRead:
    return build_research_overview(
        db,
        user_id=current_user.id,
        highlighted_signal_id=highlighted_signal_id,
    )
