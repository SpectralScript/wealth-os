"""本人投资决定的证据预览、确认与撤回。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.v1.adjustment_proposals import Proposals
from app.api.v1.portfolio_risks import risk_errors
from app.api.v1.research_projects import RequestKey, Synthesis
from app.application.investment_decisions import InvestmentDecisions
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.research_projects import ResearchResultUnavailable
from app.domain.investment_decisions import (
    DecisionCreate,
    DecisionPage,
    DecisionPreview,
    DecisionRead,
    DecisionSources,
    DecisionWithdraw,
)

router = APIRouter(prefix="/investment-decisions", tags=["investment-decisions"])


def investment_decisions(proposals: Proposals, research: Synthesis) -> InvestmentDecisions:
    return InvestmentDecisions(proposals, research)


Decisions = Annotated[InvestmentDecisions, Depends(investment_decisions)]


@contextmanager
def decision_errors() -> Iterator[None]:
    with risk_errors():
        try:
            yield
        except ExecutionNotFoundError as error:
            raise HTTPException(404, str(error)) from error
        except ExecutionForbiddenError as error:
            raise HTTPException(403, str(error)) from error
        except ResearchResultUnavailable as error:
            raise HTTPException(409, str(error)) from error


@router.post("/preview", summary="核对拟提交决定的当前证据")
def preview_decision(payload: DecisionSources, service: Decisions) -> DecisionPreview:
    with decision_errors():
        return service.preview(payload)


@router.post("", status_code=201, summary="本人确认正式决定并冻结已核对的证据")
def confirm_decision(payload: DecisionCreate, service: Decisions, key: RequestKey) -> DecisionRead:
    with decision_errors():
        return service.confirm(payload, key)


@router.get("", summary="分页查阅本人账户的决定")
def list_decisions(
    portfolio_id: str,
    account_id: str,
    service: Decisions,
    cursor: Annotated[str | None, Query(max_length=36)] = None,
) -> DecisionPage:
    with decision_errors():
        return service.list(portfolio_id, account_id, cursor)


@router.get("/{identity}", summary="回读本人决定、冻结证据与取代链")
def get_decision(
    identity: str, portfolio_id: str, account_id: str, service: Decisions
) -> DecisionRead:
    with decision_errors():
        return service.get(portfolio_id, account_id, identity)


@router.post("/{identity}/withdrawal", summary="本人撤回当前决定并记录理由")
def withdraw_decision(
    identity: str,
    portfolio_id: str,
    account_id: str,
    payload: DecisionWithdraw,
    service: Decisions,
    key: RequestKey,
) -> DecisionRead:
    with decision_errors():
        return service.withdraw(portfolio_id, account_id, identity, payload, key)
