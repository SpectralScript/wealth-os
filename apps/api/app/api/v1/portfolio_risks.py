"""本人组合冻结风险、原生运行回读及人工例外。"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query

from app.api.v1.portfolios import CurrentUser, DbSession, opening_errors
from app.application.portfolio_admission import evaluate_admission, valuation_seed
from app.application.portfolio_admission_examples import synthetic_admission
from app.application.portfolio_risk import PortfolioRisks
from app.application.program_runs import ExecutionEnvironmentError
from app.application.quant_gateway import QuantGateway, QuantGatewayError, QuantGatewayInputError
from app.domain.portfolio_admission import (
    AdmissionBase,
    AdmissionStudyRead,
    AdmissionStudyRequest,
    AdmissionValuationSeed,
)
from app.domain.portfolio_risk import (
    Id,
    PortfolioRiskAssessmentCreate,
    PortfolioRiskList,
    PortfolioRiskRead,
    RiskExceptionCreate,
)
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway

router = APIRouter(prefix="/portfolio-risks", tags=["portfolio-risks"])


def portfolio_risks(
    user: CurrentUser,
    db: DbSession,
    gateway: Annotated[QuantGateway, Depends(get_quant_gateway)],
) -> PortfolioRisks:
    return PortfolioRisks(db, user.id, frozenset(role.code for role in user.roles), gateway)


Risks = Annotated[PortfolioRisks, Depends(portfolio_risks)]


@contextmanager
def risk_errors() -> Iterator[None]:
    with opening_errors():
        try:
            yield
        except ExecutionEnvironmentError as error:
            raise HTTPException(503, str(error)) from error
        except QuantGatewayError as error:
            raise HTTPException(
                503, "固定行情或风险源码暂不可用，请恢复受管环境后重试。"
            ) from error


@router.get("", summary="分页读取本人真实账户风险记录")
def list_risks(
    portfolio_id: str,
    account_id: str,
    service: Risks,
    cursor: Annotated[str | None, Query(max_length=36)] = None,
) -> PortfolioRiskList:
    with risk_errors():
        return service.list(portfolio_id, account_id, cursor)


@router.get("/simulations/example", summary="读取组合风控合成示例")
def get_simulation_example(_user: CurrentUser) -> AdmissionStudyRequest:
    return synthetic_admission()


@router.get("/simulations/valuation", summary="读取本人固定估值作为风险模拟底稿")
def get_simulation_valuation(
    portfolio_id: Id,
    account_id: Id,
    valuation_id: Id,
    service: Risks,
) -> AdmissionValuationSeed:
    with risk_errors():
        return valuation_seed(
            service,
            AdmissionBase(
                portfolio_id=portfolio_id,
                account_id=account_id,
                valuation_id=valuation_id,
            ),
        )


@router.post("/simulations", summary="模拟五层风险审核及数量上限")
def simulate_admission(payload: AdmissionStudyRequest, service: Risks) -> AdmissionStudyRead:
    with risk_errors():
        try:
            return evaluate_admission(service, payload)
        except QuantGatewayInputError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.get("/{identity}", summary="查看风险暴露、技术结果、阈值和例外")
def get_risk(
    identity: str,
    portfolio_id: str,
    account_id: str,
    service: Risks,
) -> PortfolioRiskRead:
    with risk_errors():
        return service.get(portfolio_id, account_id, identity)


@router.post("", status_code=201, summary="固定已确认估值及风险窗口，登记平台运行")
def create_risk(payload: PortfolioRiskAssessmentCreate, service: Risks) -> PortfolioRiskRead:
    with risk_errors():
        return service.create(payload)


@router.post("/{identity}/exceptions", summary="人工批准有期限的组合风险例外")
def approve_exception(
    identity: str,
    portfolio_id: str,
    account_id: str,
    payload: RiskExceptionCreate,
    service: Risks,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128)],
) -> PortfolioRiskRead:
    with risk_errors():
        return service.approve(portfolio_id, account_id, identity, payload, key)
