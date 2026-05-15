from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import Portfolio, User
from app.schemas.portfolio import PortfolioRead, PortfolioSummaryRead, PositionRead
from app.services.portfolio import (
    get_portfolio,
    list_portfolios,
    list_positions,
    summarize_portfolio,
)

router = APIRouter(prefix="/portfolios", tags=["portfolios"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "",
    response_model=list[PortfolioRead],
    summary="列出组合",
    description="返回当前用户拥有的组合列表。",
)
def get_portfolios(current_user: CurrentUser, db: DbSession) -> list[Portfolio]:
    return list_portfolios(db, current_user.id)


@router.get(
    "/{portfolio_id}/summary",
    response_model=PortfolioSummaryRead,
    summary="获取组合汇总",
    description="返回组合现金、持仓市值、总权益和暴露占比。",
)
def get_portfolio_summary(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> PortfolioSummaryRead:
    portfolio = require_portfolio(db, user_id=current_user.id, portfolio_id=portfolio_id)
    return PortfolioSummaryRead(**summarize_portfolio(db, portfolio).__dict__)


@router.get(
    "/{portfolio_id}/positions",
    response_model=list[PositionRead],
    summary="列出组合持仓",
    description="返回指定组合的持仓列表。",
)
def get_portfolio_positions(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[PositionRead]:
    portfolio = require_portfolio(db, user_id=current_user.id, portfolio_id=portfolio_id)
    return [PositionRead.model_validate(position) for position in list_positions(db, portfolio)]


def require_portfolio(db: Session, *, user_id: str, portfolio_id: str) -> Portfolio:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该组合。")
    return portfolio
