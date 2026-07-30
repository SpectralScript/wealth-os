from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies.data_platform import DataDashboardReaderDependency
from app.api.v1.auth import get_current_user
from app.core.time import now_china
from app.db.session import get_db
from app.models import User
from app.schemas.trading import TradingOverviewRead
from app.services.trading import build_trading_overview

router = APIRouter(prefix="/trading", tags=["trading"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/overview",
    response_model=TradingOverviewRead,
    summary="获取交易中心总览",
    description="聚合当前账户持仓、交易计划、订单执行、成交记录和风控约束状态。",
)
def get_trading_overview(
    current_user: CurrentUser,
    db: DbSession,
    data_reader: DataDashboardReaderDependency,
    portfolio_id: str | None = None,
    account_id: str | None = None,
    trade_date: Annotated[date | None, Query()] = None,
    broker_type: str = "simulated",
    environment: str = "sandbox",
    workspace: Literal[
        "overview",
        "positions",
        "rebalance",
        "plans",
        "execution",
        "records",
        "risk",
    ]
    | None = None,
) -> TradingOverviewRead:
    return build_trading_overview(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        account_id=account_id,
        trade_date=trade_date or now_china().date(),
        broker_type=broker_type,
        environment=environment,
        workspace=workspace,
        data_quality_issues=data_reader.read().open_issues,
    )
