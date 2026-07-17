from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import Portfolio, User
from app.schemas.portfolio import (
    PortfolioAccountRead,
    PortfolioRead,
    PortfolioSetupCreate,
    PortfolioSetupRead,
    PortfolioSummaryRead,
    PositionRead,
)
from app.services.portfolio import (
    create_simulated_portfolio,
    get_portfolio,
    list_portfolios,
    list_positions,
    portfolio_name_exists,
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


@router.post(
    "",
    response_model=PortfolioSetupRead,
    status_code=status.HTTP_201_CREATED,
    summary="初始化模拟投资账本",
    description="创建一个投资组合和模拟现金账户，用于研究、风控、订单计划与复盘闭环。",
)
def post_portfolio_setup(
    payload: PortfolioSetupCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> PortfolioSetupRead:
    if portfolio_name_exists(db, user_id=current_user.id, name=payload.name):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该投资组合名称已存在。")

    portfolio, account = create_simulated_portfolio(
        db,
        user_id=current_user.id,
        name=payload.name,
        description=payload.description,
        account_name=payload.account_name,
        base_currency=payload.base_currency,
        initial_cash=payload.initial_cash,
    )
    db.commit()
    db.refresh(portfolio)
    db.refresh(account)
    return PortfolioSetupRead(
        portfolio=PortfolioRead.model_validate(portfolio),
        account=PortfolioAccountRead.model_validate(account),
    )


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
