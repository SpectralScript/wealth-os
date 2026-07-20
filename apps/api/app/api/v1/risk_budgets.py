from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import RiskBudget, User
from app.schemas.policy import RiskBudgetCreate, RiskBudgetRead
from app.services.auth import write_audit
from app.services.risk_budget import (
    RiskBudgetValidationError,
    create_risk_budget,
    list_risk_budgets,
)

router = APIRouter(prefix="/risk-budgets", tags=["risk-budgets"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post(
    "",
    response_model=RiskBudgetRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建风险预算版本",
)
def post_risk_budget(
    payload: RiskBudgetCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> RiskBudgetRead:
    try:
        budget = create_risk_budget(
            db,
            user_id=current_user.id,
            portfolio_id=payload.portfolio_id,
            name=payload.name,
            effective_from=payload.effective_from,
            max_portfolio_stress_loss=payload.max_portfolio_stress_loss,
            max_position_stress_contribution=(payload.max_position_stress_contribution),
            enforce_covariance_risk=payload.enforce_covariance_risk,
            max_annualized_volatility=payload.max_annualized_volatility,
            max_daily_var_ratio=payload.max_daily_var_ratio,
            max_concentration_hhi=payload.max_concentration_hhi,
            enforce_exposure_limits=payload.enforce_exposure_limits,
            max_industry_weight=payload.max_industry_weight,
            max_currency_weight=payload.max_currency_weight,
            industry_classification_scheme=payload.industry_classification_scheme,
            enforce_factor_limits=payload.enforce_factor_limits,
            factor_model_code=payload.factor_model_code,
            factor_exposure_max_age_days=payload.factor_exposure_max_age_days,
            factor_limits=[item.model_dump(mode="json") for item in payload.factor_limits],
            enforce_liquidity=payload.enforce_liquidity,
            liquidity_lookback_days=payload.liquidity_lookback_days,
            max_daily_participation=payload.max_daily_participation,
            max_position_exit_days=payload.max_position_exit_days,
            market_shocks=[shock.model_dump(mode="json") for shock in payload.market_shocks],
            rationale=payload.rationale,
        )
    except RiskBudgetValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    write_audit(
        db,
        action="risk_budget.create",
        entity_type="risk_budget",
        entity_id=budget.id,
        user_id=current_user.id,
        message="风险预算新版本已生效。",
        details={
            "portfolio_id": budget.portfolio_id,
            "version": budget.version,
            "effective_from": budget.effective_from.isoformat(),
            "enforce_exposure_limits": budget.enforce_exposure_limits,
            "max_industry_weight": str(budget.max_industry_weight),
            "max_currency_weight": str(budget.max_currency_weight),
            "industry_classification_scheme": (budget.industry_classification_scheme),
            "enforce_factor_limits": budget.enforce_factor_limits,
            "factor_model_code": budget.factor_model_code,
            "factor_exposure_max_age_days": budget.factor_exposure_max_age_days,
            "factor_limits": budget.factor_limits,
        },
    )
    db.commit()
    return RiskBudgetRead.model_validate(budget)


@router.get(
    "",
    response_model=list[RiskBudgetRead],
    summary="列出风险预算版本",
)
def get_risk_budgets(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
) -> list[RiskBudget]:
    return list_risk_budgets(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
    )
