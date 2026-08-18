from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.portfolios import require_portfolio
from app.db.session import get_db
from app.models import RiskCheckResult, User
from app.schemas.risk import (
    RiskCheckCreate,
    RiskCheckResultRead,
)
from app.services.risk import execute_risk_check, list_risk_check_results

router = APIRouter(prefix="/risk", tags=["risk"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.post(
    "/checks",
    response_model=RiskCheckResultRead,
    status_code=status.HTTP_201_CREATED,
    summary="执行风控检查",
    description="对交易意图执行风控检查并保存可审计证据。",
)
def post_risk_check(
    payload: RiskCheckCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> RiskCheckResultRead:
    portfolio = require_portfolio(db, user_id=current_user.id, portfolio_id=payload.portfolio_id)
    try:
        result = execute_risk_check(
            db,
            portfolio=portfolio,
            check_type=payload.check_type,
            market=payload.market,
            symbol=payload.symbol,
            side=payload.side,
            quantity=payload.quantity,
            price=payload.price,
            trade_date=payload.trade_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(result)
    return RiskCheckResultRead.model_validate(result)


@router.get(
    "/checks",
    response_model=list[RiskCheckResultRead],
    summary="列出风控检查结果",
    description="返回当前用户组合的风控检查结果，支持按组合和状态筛选。",
)
def get_risk_checks(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    status: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[RiskCheckResult]:
    return list_risk_check_results(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        status=status,
        limit=limit,
        offset=offset,
    )
