from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import PortfolioOptimizationRun, User
from app.schemas.optimization import (
    PortfolioOptimizationAdoptRequest,
    PortfolioOptimizationCreate,
    PortfolioOptimizationRejectRequest,
    PortfolioOptimizationRunRead,
)
from app.services.portfolio_optimizations import (
    PortfolioOptimizationValidationError,
    adopt_portfolio_optimization,
    create_portfolio_optimization,
    list_portfolio_optimizations,
    reject_portfolio_optimization,
)

router = APIRouter(prefix="/portfolio-optimizations", tags=["portfolio-optimizations"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "",
    response_model=PortfolioOptimizationRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="生成受约束组合优化候选",
    description=(
        "基于活动目标组合、最新 ready 风险快照和已冻结行业/因子证据，"
        "使用 PyPortfolioOpt 生成不可变最低方差候选；不会直接改仓或下单。"
    ),
)
def post_portfolio_optimization(
    payload: PortfolioOptimizationCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> PortfolioOptimizationRunRead:
    try:
        run = create_portfolio_optimization(
            db,
            user_id=current_user.id,
            portfolio_id=payload.portfolio_id,
            source_target_portfolio_id=payload.source_target_portfolio_id,
            risk_snapshot_id=payload.risk_snapshot_id,
            max_turnover=payload.max_turnover,
            max_asset_weight=payload.max_asset_weight,
            l2_gamma=payload.l2_gamma,
            preserve_industry_exposure=payload.preserve_industry_exposure,
            industry_tolerance=payload.industry_tolerance,
            preserve_factor_exposure=payload.preserve_factor_exposure,
            factor_tolerance=payload.factor_tolerance,
            industry_constraints=payload.industry_constraints,
            factor_constraints=payload.factor_constraints,
            idempotency_key=payload.idempotency_key,
        )
    except PortfolioOptimizationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(run)
    return PortfolioOptimizationRunRead.model_validate(run)


@router.get(
    "",
    response_model=list[PortfolioOptimizationRunRead],
    summary="列出组合优化候选",
    description="按生成时间倒序返回当前用户的不可变组合优化运行和人工决策状态。",
)
def get_portfolio_optimizations(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
) -> list[PortfolioOptimizationRun]:
    return list_portfolio_optimizations(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )


@router.post(
    "/{run_id}/adopt",
    response_model=PortfolioOptimizationRunRead,
    summary="采纳组合优化候选",
    description="经人工确认后，以候选权重创建新的不可变目标组合版本，不直接生成订单。",
)
def post_portfolio_optimization_adopt(
    run_id: str,
    payload: PortfolioOptimizationAdoptRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PortfolioOptimizationRunRead:
    try:
        run = adopt_portfolio_optimization(
            db,
            user_id=current_user.id,
            run_id=run_id,
            expected_review_version=payload.expected_review_version,
            target_name=payload.target_name,
            reason=payload.reason,
        )
    except PortfolioOptimizationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(run)
    return PortfolioOptimizationRunRead.model_validate(run)


@router.post(
    "/{run_id}/reject",
    response_model=PortfolioOptimizationRunRead,
    summary="驳回组合优化候选",
    description="记录驳回理由和审查版本，保留优化输入及求解证据。",
)
def post_portfolio_optimization_reject(
    run_id: str,
    payload: PortfolioOptimizationRejectRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> PortfolioOptimizationRunRead:
    try:
        run = reject_portfolio_optimization(
            db,
            user_id=current_user.id,
            run_id=run_id,
            expected_review_version=payload.expected_review_version,
            reason=payload.reason,
        )
    except PortfolioOptimizationValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    db.commit()
    db.refresh(run)
    return PortfolioOptimizationRunRead.model_validate(run)
