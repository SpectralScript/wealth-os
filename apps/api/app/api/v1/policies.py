from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import InvestmentPolicy, User
from app.schemas.policy import InvestmentPolicyCreate, InvestmentPolicyRead
from app.services.auth import write_audit
from app.services.policy import (
    InvestmentPolicyValidationError,
    create_investment_policy,
    list_investment_policies,
)

router = APIRouter(prefix="/investment-policies", tags=["investment-policies"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "",
    response_model=InvestmentPolicyRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建投资政策版本",
    description="保存新的组合级投资政策，并将此前活动版本标记为已取代。",
)
def post_investment_policy(
    payload: InvestmentPolicyCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> InvestmentPolicyRead:
    try:
        policy = create_investment_policy(
            db,
            user_id=current_user.id,
            portfolio_id=payload.portfolio_id,
            name=payload.name,
            effective_from=payload.effective_from,
            allowed_markets=payload.allowed_markets,
            min_cash_weight=payload.min_cash_weight,
            max_cash_weight=payload.max_cash_weight,
            max_position_weight=payload.max_position_weight,
            max_turnover=payload.max_turnover,
            min_trade_weight=payload.min_trade_weight,
            benchmark_market=payload.benchmark_market,
            benchmark_symbol=payload.benchmark_symbol,
            transaction_costs=(
                [profile.model_dump(mode="json") for profile in payload.transaction_costs]
                if payload.transaction_costs is not None
                else None
            ),
            rationale=payload.rationale,
        )
    except InvestmentPolicyValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    write_audit(
        db,
        action="investment_policy.create",
        entity_type="investment_policy",
        entity_id=policy.id,
        user_id=current_user.id,
        message="投资政策新版本已生效。",
        details={
            "portfolio_id": policy.portfolio_id,
            "version": policy.version,
            "effective_from": policy.effective_from.isoformat(),
        },
    )
    db.commit()
    return InvestmentPolicyRead.model_validate(policy)


@router.get(
    "",
    response_model=list[InvestmentPolicyRead],
    summary="列出投资政策版本",
)
def get_investment_policies(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
) -> list[InvestmentPolicy]:
    return list_investment_policies(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )
