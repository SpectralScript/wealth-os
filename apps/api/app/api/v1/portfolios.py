from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.method_allocations import AllocationCommand, AllocationView, allocation
from app.application.portfolio_opening import (
    OpeningConflict,
    OpeningForbidden,
    OpeningLedger,
    OpeningNotFound,
)
from app.db.session import get_db
from app.domain.portfolio_opening import (
    ExternalAccountCreate,
    ExternalPortfolioCreate,
    OpeningFactCreate,
    OpeningFactRead,
    OpeningHistory,
)
from app.models import Portfolio, User
from app.schemas.portfolio import (
    PortfolioAccountCreate,
    PortfolioAccountRead,
    PortfolioRead,
    PortfolioSetupCreate,
    PortfolioSetupRead,
    PortfolioSummaryRead,
    PositionLotRead,
    PositionRead,
)
from app.services.fx_rates import FxRateError
from app.services.portfolio import (
    create_simulated_account,
    create_simulated_portfolio,
    get_portfolio,
    list_portfolios,
    list_positions,
    portfolio_name_exists,
    summarize_portfolio,
)
from app.services.position_lots import list_position_lots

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
    description="创建投资组合、模拟现金账户和默认现金风控规则，用于研究、订单计划与复盘闭环。",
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


@router.post(
    "/{portfolio_id}/accounts",
    response_model=PortfolioAccountRead,
    status_code=status.HTTP_201_CREATED,
    summary="新增模拟账本账户",
    description=(
        "在既有组合下新增 CNY、HKD 或 USD 模拟账户；外币账户创建前必须已有两期可用的正式 FX 汇率。"
    ),
)
def post_portfolio_account(
    portfolio_id: str,
    payload: PortfolioAccountCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> PortfolioAccountRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有新增账本账户的权限。",
        )
    try:
        account = create_simulated_account(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            name=payload.name,
            currency=payload.currency,
            initial_cash=payload.initial_cash,
        )
    except (FxRateError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(account)
    return PortfolioAccountRead.model_validate(account)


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


@router.get(
    "/{portfolio_id}/position-lots",
    response_model=list[PositionLotRead],
    summary="列出持仓批次",
    description="返回组合持仓的 FIFO 成本批次、剩余成本基础和策略归属证据。",
)
def get_portfolio_position_lots(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
    account_id: str | None = None,
    instrument_id: str | None = None,
    lot_status: str | None = "open",
) -> list[PositionLotRead]:
    portfolio = require_portfolio(db, user_id=current_user.id, portfolio_id=portfolio_id)
    lots = list_position_lots(
        db,
        portfolio_id=portfolio.id,
        account_id=account_id,
        instrument_id=instrument_id,
        status=lot_status,
    )
    return [PositionLotRead.model_validate(lot) for lot in lots]


def require_portfolio(db: Session, *, user_id: str, portfolio_id: str) -> Portfolio:
    portfolio = get_portfolio(db, user_id=user_id, portfolio_id=portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该组合。")
    return portfolio


def opening_ledger(current_user: CurrentUser, db: DbSession) -> OpeningLedger:
    return OpeningLedger(db, current_user.id, frozenset(role.code for role in current_user.roles))


Opening = Annotated[OpeningLedger, Depends(opening_ledger)]


@contextmanager
def opening_errors() -> Iterator[None]:
    try:
        yield
    except OpeningNotFound as error:
        raise HTTPException(404, str(error)) from error
    except OpeningForbidden as error:
        raise HTTPException(403, str(error)) from error
    except OpeningConflict as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/actual", summary="列出本人的真实账本组合")
def get_actual_portfolios(opening: Opening) -> list[PortfolioRead]:
    return [PortfolioRead.model_validate(row) for row in opening.list_portfolios()]


@router.post("/actual", status_code=201, summary="创建真实组合及首个内部账户")
def create_actual_portfolio(
    payload: ExternalPortfolioCreate, opening: Opening
) -> PortfolioSetupRead:
    with opening_errors():
        portfolio, account = opening.create_portfolio(payload)
        return PortfolioSetupRead(
            portfolio=PortfolioRead.model_validate(portfolio),
            account=PortfolioAccountRead.model_validate(account),
        )


@router.get("/{portfolio_id}/actual-accounts", summary="核对真实账户现金和可用余额")
def get_actual_accounts(portfolio_id: str, opening: Opening) -> list[PortfolioAccountRead]:
    with opening_errors():
        return [
            PortfolioAccountRead.model_validate(row) for row in opening.list_accounts(portfolio_id)
        ]


@router.post("/{portfolio_id}/actual-accounts", status_code=201, summary="新增同组合下的真实账户")
def create_actual_account(
    portfolio_id: str, payload: ExternalAccountCreate, opening: Opening
) -> PortfolioAccountRead:
    with opening_errors():
        return PortfolioAccountRead.model_validate(opening.create_account(portfolio_id, payload))


@router.get(
    "/{portfolio_id}/actual-accounts/{account_id}/opening-facts", summary="分页回读期初与修正版本"
)
def list_opening_facts(
    portfolio_id: str,
    account_id: str,
    opening: Opening,
    before: Annotated[int | None, Query(ge=1)] = None,
) -> OpeningHistory:
    with opening_errors():
        return opening.history(portfolio_id, account_id, before)


@router.get(
    "/{portfolio_id}/actual-accounts/{account_id}/opening-facts/{version}",
    summary="回读指定期初版本",
)
def get_opening_fact(
    portfolio_id: str, account_id: str, version: int, opening: Opening
) -> OpeningFactRead:
    with opening_errors():
        return opening.read(portfolio_id, account_id, version)


@router.post(
    "/{portfolio_id}/actual-accounts/{account_id}/opening-facts",
    status_code=201,
    summary="确认期初或在未发生后续事实时登记修正",
)
def confirm_opening_fact(
    portfolio_id: str,
    account_id: str,
    payload: OpeningFactCreate,
    opening: Opening,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> OpeningFactRead:
    with opening_errors():
        return opening.confirm(portfolio_id, account_id, payload, key)


@router.get(
    "/{portfolio_id}/actual-accounts/{account_id}/methods", summary="按投资方法核对现金和成本批次"
)
def get_methods(
    portfolio_id: str, account_id: str, opening: Opening, version: int | None = None
) -> AllocationView:
    with opening_errors():
        return allocation(opening, portfolio_id, account_id, version=version)


@router.post(
    "/{portfolio_id}/actual-accounts/{account_id}/methods", summary="确认当前账本的投资方法归属"
)
def save_methods(
    portfolio_id: str,
    account_id: str,
    opening: Opening,
    payload: AllocationCommand,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> AllocationView:
    with opening_errors():
        return allocation(opening, portfolio_id, account_id, payload, key)
