"""本人结果核验的预览、登记与历史回读。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.investment_decisions import Decisions, decision_errors
from app.api.v1.portfolios import CurrentUser, DbSession
from app.api.v1.research_projects import RequestKey
from app.application.decision_outcome_evidence import DecisionOutcomeEvidence
from app.application.decision_outcomes import DecisionOutcomes
from app.application.portfolio_performance import PortfolioPerformance
from app.application.quant_gateway import QuantGateway
from app.domain.decision_outcomes import (
    OutcomeCreate,
    OutcomePage,
    OutcomePreview,
    OutcomeRead,
    OutcomeSources,
)
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

router = APIRouter(prefix="/decision-outcomes", tags=["decision-outcomes"])


def decision_outcomes(
    decisions: Decisions,
    user: CurrentUser,
    db: DbSession,
    gateway: Annotated[QuantGateway, Depends(get_quant_gateway)],
) -> DecisionOutcomes:
    roles = frozenset(role.code for role in user.roles)
    return DecisionOutcomes(
        DecisionOutcomeEvidence(decisions, PortfolioPerformance(db, user.id, roles, gateway))
    )


Outcomes = Annotated[DecisionOutcomes, Depends(decision_outcomes)]


@router.post("/preview", summary="核对原决定、有效成交、估值及区间归因")
def preview_outcome(payload: OutcomeSources, service: Outcomes) -> OutcomePreview:
    with decision_errors():
        return service.evidence.preview(payload)


@router.post("", status_code=201, summary="保存已复核结果、差异、复盘与改进行动")
def record_outcome(payload: OutcomeCreate, service: Outcomes, key: RequestKey) -> OutcomeRead:
    with decision_errors():
        return service.record(payload, key)


@router.get("", summary="分页查看本人账户的核验历史")
def list_outcomes(
    portfolio_id: str,
    account_id: str,
    service: Outcomes,
    decision_id: Annotated[str | None, Query(max_length=36)] = None,
    cursor: Annotated[str | None, Query(max_length=36)] = None,
) -> OutcomePage:
    with decision_errors():
        return service.list(portfolio_id, account_id, decision_id, cursor)


@router.get("/{identity}", summary="读取固定结果核验与当前冲销提示")
def get_outcome(
    identity: str, portfolio_id: str, account_id: str, service: Outcomes
) -> OutcomeRead:
    with decision_errors():
        return service.get(portfolio_id, account_id, identity)
