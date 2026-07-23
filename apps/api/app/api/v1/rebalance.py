from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.rebalance import (
    RebalanceProposalNotFoundError,
    RebalanceValidationError,
    TargetPortfolioValidationError,
    adjust_rebalance_use_case,
    approve_rebalance_use_case,
    batch_approve_rebalance_use_case,
    calculate_rebalance_proposal_use_case,
    compose_target_portfolio_use_case,
    convert_rebalance_use_case,
    create_rebalance_fx_plan_use_case,
    create_target_portfolio_use_case,
    query_rebalance_proposals,
    query_target_portfolios,
    reject_rebalance_use_case,
)
from app.db.session import get_db
from app.models import User
from app.schemas.fx_conversion import FxConversionPlanRead
from app.schemas.rebalance import (
    MultiStrategyTargetCreate,
    RebalanceAdjustRequest,
    RebalanceApproveRequest,
    RebalanceBatchApproveRequest,
    RebalanceCalculateRequest,
    RebalanceFxPlanCreateRequest,
    RebalanceProposalRead,
    RebalanceRejectRequest,
    TargetPortfolioCreate,
    TargetPortfolioRead,
)

router = APIRouter(prefix="/rebalance", tags=["rebalance"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "/targets/compose",
    response_model=TargetPortfolioRead,
    status_code=status.HTTP_201_CREATED,
    summary="合并多策略目标组合",
    description="按资金袖套分配合并多个策略版本，并保留每个证券的策略贡献证据。",
)
def post_multi_strategy_target(
    payload: MultiStrategyTargetCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> TargetPortfolioRead:
    try:
        return compose_target_portfolio_use_case(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except TargetPortfolioValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/targets",
    response_model=TargetPortfolioRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建目标组合版本",
    description="按永久证券身份保存目标权重与现金目标，权重总和必须等于 1。",
)
def post_target_portfolio(
    payload: TargetPortfolioCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> TargetPortfolioRead:
    try:
        return create_target_portfolio_use_case(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except TargetPortfolioValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/targets",
    response_model=list[TargetPortfolioRead],
    summary="列出目标组合版本",
)
def get_target_portfolios(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
) -> list[TargetPortfolioRead]:
    return query_target_portfolios(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )


@router.post(
    "/targets/{target_portfolio_id}/proposals",
    response_model=RebalanceProposalRead,
    status_code=status.HTTP_201_CREATED,
    summary="计算再平衡建议",
    description="基于账户现金、当前持仓、目标权重、价格和最小交易单位生成可审查建议。",
)
def post_rebalance_proposal(
    target_portfolio_id: str,
    payload: RebalanceCalculateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> RebalanceProposalRead:
    try:
        return calculate_rebalance_proposal_use_case(
            db,
            user_id=current_user.id,
            target_portfolio_id=target_portfolio_id,
            payload=payload,
        )
    except RebalanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/proposals",
    response_model=list[RebalanceProposalRead],
    summary="列出再平衡建议",
)
def get_rebalance_proposals(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
) -> list[RebalanceProposalRead]:
    return query_rebalance_proposals(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )


@router.post(
    "/proposals/{proposal_id}/fx-requirements/{requirement_id}/plan",
    response_model=FxConversionPlanRead,
    status_code=status.HTTP_201_CREATED,
    summary="为再平衡资金缺口创建换汇计划",
    description=(
        "按当前正式 FX 版本重新定价，为目标币种现金缺口生成显式换汇计划；"
        "换汇结算后必须重新计算再平衡。"
    ),
)
def post_rebalance_fx_conversion_plan(
    proposal_id: str,
    requirement_id: str,
    payload: RebalanceFxPlanCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> FxConversionPlanRead:
    try:
        return create_rebalance_fx_plan_use_case(
            db,
            user_id=current_user.id,
            proposal_id=proposal_id,
            requirement_id=requirement_id,
            payload=payload,
        )
    except RebalanceProposalNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到再平衡建议。",
        ) from exc
    except RebalanceValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/proposals/batch-approve",
    response_model=list[RebalanceProposalRead],
    summary="批量批准再平衡建议",
    description="逐项校验审查版本和说明；任一失败时整批回滚，不产生部分批准。",
)
def post_rebalance_batch_approve(
    payload: RebalanceBatchApproveRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> list[RebalanceProposalRead]:
    try:
        return batch_approve_rebalance_use_case(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except RebalanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/proposals/{proposal_id}/adjust",
    response_model=RebalanceProposalRead,
    summary="调整再平衡建议",
    description="在批准前按最小交易单位下调或跳过调仓腿，并保存不可变调整版本。",
)
def post_rebalance_adjust(
    proposal_id: str,
    payload: RebalanceAdjustRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> RebalanceProposalRead:
    try:
        return adjust_rebalance_use_case(
            db,
            user_id=current_user.id,
            proposal_id=proposal_id,
            payload=payload,
        )
    except RebalanceProposalNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到再平衡建议。",
        ) from exc
    except RebalanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=RebalanceProposalRead,
    summary="批准再平衡建议",
    description="使用乐观版本号批准未阻断且未过期的建议；需关注建议必须填写说明。",
)
def post_rebalance_approve(
    proposal_id: str,
    payload: RebalanceApproveRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> RebalanceProposalRead:
    try:
        return approve_rebalance_use_case(
            db,
            user_id=current_user.id,
            proposal_id=proposal_id,
            payload=payload,
        )
    except RebalanceProposalNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到再平衡建议。",
        ) from exc
    except RebalanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=RebalanceProposalRead,
    summary="拒绝再平衡建议",
    description="使用乐观版本号拒绝尚未转换的建议，并保留拒绝原因和审计记录。",
)
def post_rebalance_reject(
    proposal_id: str,
    payload: RebalanceRejectRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> RebalanceProposalRead:
    try:
        return reject_rebalance_use_case(
            db,
            user_id=current_user.id,
            proposal_id=proposal_id,
            payload=payload,
        )
    except RebalanceProposalNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到再平衡建议。",
        ) from exc
    except RebalanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/proposals/{proposal_id}/convert",
    response_model=RebalanceProposalRead,
    summary="生成订单草稿",
    description="将已批准建议中的可执行调仓腿转换为订单草稿，后续仍需逐笔风控和人工提交。",
)
def post_rebalance_convert(
    proposal_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> RebalanceProposalRead:
    try:
        return convert_rebalance_use_case(
            db,
            user_id=current_user.id,
            proposal_id=proposal_id,
        )
    except RebalanceProposalNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到再平衡建议。",
        ) from exc
    except (RebalanceValidationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
