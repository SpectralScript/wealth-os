"""本人调整建议的登记与只读回查。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.portfolio_risks import Risks, risk_errors
from app.application.adjustment_proposals import AdjustmentProposals
from app.domain.adjustment_proposals import (
    AdjustmentProposalCreate,
    AdjustmentProposalList,
    AdjustmentProposalRead,
)

router = APIRouter(prefix="/adjustment-proposals", tags=["adjustment-proposals"])


def adjustment_proposals(risks: Risks) -> AdjustmentProposals:
    return AdjustmentProposals(risks)


Proposals = Annotated[AdjustmentProposals, Depends(adjustment_proposals)]


@router.get("", summary="分页读取本人账户的调整建议")
def list_proposals(
    portfolio_id: str,
    account_id: str,
    service: Proposals,
    cursor: Annotated[str | None, Query(max_length=36)] = None,
) -> AdjustmentProposalList:
    with risk_errors():
        return service.list(portfolio_id, account_id, cursor)


@router.get("/{identity}", summary="查看固定调整建议、备选方案及成本证据")
def get_proposal(
    identity: str, portfolio_id: str, account_id: str, service: Proposals
) -> AdjustmentProposalRead:
    with risk_errors():
        return service.get(portfolio_id, account_id, identity)


@router.post("", status_code=201, summary="冻结已核对风险并登记调整候选运行")
def create_proposal(
    payload: AdjustmentProposalCreate, service: Proposals
) -> AdjustmentProposalRead:
    with risk_errors():
        return service.create(payload)
