from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.portfolios import require_portfolio
from app.db.session import get_db
from app.models import RiskCheckResult, RiskSnapshot, User
from app.schemas.risk import (
    RiskCheckCreate,
    RiskCheckResultRead,
    RiskSnapshotCreate,
    RiskSnapshotRead,
)
from app.services.risk import execute_risk_check, list_risk_check_results
from app.services.risk_analytics import (
    RiskAnalyticsError,
    create_portfolio_risk_snapshot,
    list_portfolio_risk_snapshots,
)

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


@router.post(
    "/snapshots",
    response_model=RiskSnapshotRead,
    status_code=status.HTTP_201_CREATED,
    summary="生成组合协方差与历史尾部风险快照",
    description=(
        "基于点时复权日线与当前持仓，使用 Ledoit–Wolf 收缩协方差估计生成"
        "不可变、可复现的组合波动率、正态 VaR/ES 和风险贡献；同时以当前"
        "及目标固定权重重放同一收益矩阵，保存历史 VaR/ES、最差情景与回撤。"
    ),
)
def post_risk_snapshot(
    payload: RiskSnapshotCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> RiskSnapshotRead:
    try:
        snapshot = create_portfolio_risk_snapshot(
            db,
            user_id=current_user.id,
            portfolio_id=payload.portfolio_id,
            as_of=payload.as_of,
            lookback_days=payload.lookback_days,
            minimum_observations=payload.minimum_observations,
            target_portfolio_id=payload.target_portfolio_id,
            account_ids=payload.account_ids,
            dataset_snapshot_id=payload.dataset_snapshot_id,
        )
    except RiskAnalyticsError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(snapshot)
    return RiskSnapshotRead.model_validate(snapshot)


@router.get(
    "/snapshots",
    response_model=list[RiskSnapshotRead],
    summary="列出组合风险快照",
    description="按日期倒序返回当前用户的不可变协方差与历史尾部风险快照。",
)
def get_risk_snapshots(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
) -> list[RiskSnapshot]:
    return list_portfolio_risk_snapshots(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )
