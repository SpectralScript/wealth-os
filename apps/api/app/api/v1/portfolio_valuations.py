"""本人真实账户的固定估值提交与回读。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.v1.portfolios import CurrentUser, DbSession, opening_errors
from app.application.portfolio_valuation import PortfolioValuations, ValuationRejected
from app.application.quant_gateway import (
    QuantGateway,
    QuantGatewayError,
    QuantGatewayInputError,
)
from app.domain.portfolio_valuation import ValuationCreate, ValuationDetails, ValuationHistory
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

router = APIRouter(prefix="/portfolio-valuations", tags=["portfolio-valuations"])


def portfolio_valuations(
    current_user: CurrentUser,
    db: DbSession,
    gateway: Annotated[QuantGateway, Depends(get_quant_gateway)],
) -> PortfolioValuations:
    roles = frozenset(role.code for role in current_user.roles)
    return PortfolioValuations(db, current_user.id, roles, gateway)


Valuations = Annotated[PortfolioValuations, Depends(portfolio_valuations)]


@router.get("", summary="读取当前账本时点与本人固定估值回执")
def list_valuations(
    portfolio_id: str,
    account_id: str,
    service: Valuations,
    cursor: Annotated[str | None, Query(max_length=36)] = None,
) -> ValuationHistory:
    with opening_errors():
        return service.list(portfolio_id, account_id, cursor)


@router.get("/{identity}", summary="回读固定估值与账本、行情和汇率凭据")
def get_valuation(
    identity: str,
    portfolio_id: str,
    account_id: str,
    service: Valuations,
) -> ValuationDetails:
    with opening_errors():
        return service.get(portfolio_id, account_id, identity)


@router.post("", status_code=201, summary="冻结已确认账本与日收盘价并保存估值")
def create_valuation(payload: ValuationCreate, service: Valuations) -> ValuationDetails:
    with opening_errors():
        try:
            return service.freeze(payload)
        except ValuationRejected as error:
            raise HTTPException(422, {"code": error.code, "message": str(error)}) from error
        except QuantGatewayInputError as error:
            raise HTTPException(
                422, {"code": "valuation_input_invalid", "message": str(error)}
            ) from error
        except QuantGatewayError as error:
            raise HTTPException(
                503,
                {
                    "code": "valuation_source_unavailable",
                    "message": "固定行情或估值源码暂不可用，请恢复受管数据及开发环境后重试。",
                },
            ) from error
