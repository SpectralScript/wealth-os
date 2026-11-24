"""查询真实组合固定区间绩效、价格基准及金额归因。"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.v1.portfolios import CurrentUser, DbSession, opening_errors
from app.application.portfolio_performance import PortfolioPerformance
from app.application.portfolio_valuation import ValuationRejected
from app.application.quant_gateway import QuantGateway, QuantGatewayError, QuantGatewayInputError
from app.domain.portfolio_performance import PerformanceQuery, PerformanceRead
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

router = APIRouter(prefix="/portfolio-performance", tags=["portfolio-performance"])


@router.get("", summary="计算本人固定区间的组合绩效和金额归因")
def get_portfolio_performance(
    payload: Annotated[PerformanceQuery, Query()],
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    gateway: Annotated[QuantGateway, Depends(get_quant_gateway)],
) -> PerformanceRead:
    response.headers["Cache-Control"] = "private, no-store"
    service = PortfolioPerformance(
        db, current_user.id, frozenset(r.code for r in current_user.roles), gateway
    )
    with opening_errors():
        try:
            return service.evaluate(payload)
        except ValuationRejected as error:
            raise HTTPException(422, {"code": error.code, "message": str(error)}) from error
        except QuantGatewayInputError as error:
            raise HTTPException(
                422, {"code": "performance_input_invalid", "message": str(error)}
            ) from error
        except QuantGatewayError as error:
            raise HTTPException(
                503,
                {
                    "code": "performance_source_unavailable",
                    "message": "固定基准或绩效源码暂不可用，请恢复受管数据与开发环境后重试。",
                },
            ) from error
