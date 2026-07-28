from sqlalchemy.orm import Session

from app.models import RebalanceProposal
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
from app.services.rebalance import (
    RebalanceValidationError,
    StrategySleeve,
    StrategySleevePosition,
    TargetAllocation,
    TargetPortfolioValidationError,
    adjust_rebalance_proposal,
    approve_rebalance_proposal,
    batch_approve_rebalance_proposals,
    calculate_rebalance_proposal,
    convert_rebalance_to_order_plans,
    create_multi_strategy_target,
    create_rebalance_fx_conversion_plan,
    create_target_portfolio,
    get_rebalance_proposal,
    list_rebalance_proposals,
    list_target_portfolios,
    reject_rebalance_proposal,
)

__all__ = [
    "RebalanceProposalNotFoundError",
    "RebalanceValidationError",
    "TargetPortfolioValidationError",
]


class RebalanceProposalNotFoundError(LookupError):
    """再平衡建议不存在或不属于当前用户。"""


def compose_target_portfolio_use_case(
    db: Session,
    *,
    user_id: str,
    payload: MultiStrategyTargetCreate,
) -> TargetPortfolioRead:
    target = create_multi_strategy_target(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        name=payload.name,
        as_of=payload.as_of,
        cash_target_weight=payload.cash_target_weight,
        rationale=payload.rationale,
        sleeves=[
            StrategySleeve(
                strategy_version_id=sleeve.strategy_version_id,
                strategy_run_id=sleeve.strategy_run_id,
                allocation_weight=sleeve.allocation_weight,
                positions=[
                    StrategySleevePosition(
                        market=position.market,
                        symbol=position.symbol,
                        instrument_weight=position.instrument_weight,
                        rationale=position.rationale,
                    )
                    for position in sleeve.positions
                ],
            )
            for sleeve in payload.sleeves
        ],
    )
    db.commit()
    return TargetPortfolioRead.model_validate(target)


def create_target_portfolio_use_case(
    db: Session,
    *,
    user_id: str,
    payload: TargetPortfolioCreate,
) -> TargetPortfolioRead:
    target = create_target_portfolio(
        db,
        user_id=user_id,
        portfolio_id=payload.portfolio_id,
        name=payload.name,
        as_of=payload.as_of,
        source_type=payload.source_type,
        source_id=payload.source_id,
        cash_target_weight=payload.cash_target_weight,
        rationale=payload.rationale,
        allocations=[
            TargetAllocation(
                market=position.market,
                symbol=position.symbol,
                target_weight=position.target_weight,
                rationale=position.rationale,
            )
            for position in payload.positions
        ],
    )
    db.commit()
    return TargetPortfolioRead.model_validate(target)


def query_target_portfolios(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None,
    limit: int,
) -> list[TargetPortfolioRead]:
    return [
        TargetPortfolioRead.model_validate(target)
        for target in list_target_portfolios(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            limit=limit,
        )
    ]


def calculate_rebalance_proposal_use_case(
    db: Session,
    *,
    user_id: str,
    target_portfolio_id: str,
    payload: RebalanceCalculateRequest,
) -> RebalanceProposalRead:
    proposal = calculate_rebalance_proposal(
        db,
        user_id=user_id,
        target_portfolio_id=target_portfolio_id,
        account_id=payload.account_id,
        account_ids=payload.account_ids,
        dataset_snapshot_id=payload.dataset_snapshot_id,
        min_trade_weight=payload.min_trade_weight,
        expires_in_days=payload.expires_in_days,
    )
    db.commit()
    return RebalanceProposalRead.model_validate(proposal)


def query_rebalance_proposals(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str | None,
    limit: int,
) -> list[RebalanceProposalRead]:
    return [
        RebalanceProposalRead.model_validate(proposal)
        for proposal in list_rebalance_proposals(
            db,
            user_id=user_id,
            portfolio_id=portfolio_id,
            limit=limit,
        )
    ]


def create_rebalance_fx_plan_use_case(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
    requirement_id: str,
    payload: RebalanceFxPlanCreateRequest,
) -> FxConversionPlanRead:
    proposal = require_rebalance_proposal(db, user_id=user_id, proposal_id=proposal_id)
    creation = create_rebalance_fx_conversion_plan(
        db,
        user_id=user_id,
        proposal=proposal,
        requirement_id=requirement_id,
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
    )
    db.commit()
    return FxConversionPlanRead.model_validate(creation.plan)


def batch_approve_rebalance_use_case(
    db: Session,
    *,
    user_id: str,
    payload: RebalanceBatchApproveRequest,
) -> list[RebalanceProposalRead]:
    proposals = batch_approve_rebalance_proposals(
        db,
        user_id=user_id,
        approvals=[
            (item.proposal_id, item.expected_review_version, item.note)
            for item in payload.items
        ],
    )
    db.commit()
    return [RebalanceProposalRead.model_validate(proposal) for proposal in proposals]


def adjust_rebalance_use_case(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
    payload: RebalanceAdjustRequest,
) -> RebalanceProposalRead:
    proposal = require_rebalance_proposal(db, user_id=user_id, proposal_id=proposal_id)
    proposal = adjust_rebalance_proposal(
        db,
        proposal=proposal,
        expected_review_version=payload.expected_review_version,
        reason=payload.reason,
        quantity_updates=[(leg.leg_id, leg.suggested_quantity) for leg in payload.legs],
    )
    db.commit()
    return RebalanceProposalRead.model_validate(proposal)


def approve_rebalance_use_case(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
    payload: RebalanceApproveRequest,
) -> RebalanceProposalRead:
    proposal = require_rebalance_proposal(db, user_id=user_id, proposal_id=proposal_id)
    approve_rebalance_proposal(
        db,
        proposal=proposal,
        expected_review_version=payload.expected_review_version,
        note=payload.note,
    )
    db.commit()
    return RebalanceProposalRead.model_validate(proposal)


def reject_rebalance_use_case(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
    payload: RebalanceRejectRequest,
) -> RebalanceProposalRead:
    proposal = require_rebalance_proposal(db, user_id=user_id, proposal_id=proposal_id)
    reject_rebalance_proposal(
        db,
        proposal=proposal,
        expected_review_version=payload.expected_review_version,
        reason=payload.reason,
    )
    db.commit()
    return RebalanceProposalRead.model_validate(proposal)


def convert_rebalance_use_case(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
) -> RebalanceProposalRead:
    proposal = require_rebalance_proposal(db, user_id=user_id, proposal_id=proposal_id)
    convert_rebalance_to_order_plans(db, proposal=proposal)
    db.commit()
    return RebalanceProposalRead.model_validate(proposal)


def require_rebalance_proposal(
    db: Session,
    *,
    user_id: str,
    proposal_id: str,
) -> RebalanceProposal:
    proposal = get_rebalance_proposal(db, user_id=user_id, proposal_id=proposal_id)
    if proposal is None:
        raise RebalanceProposalNotFoundError(proposal_id)
    return proposal
