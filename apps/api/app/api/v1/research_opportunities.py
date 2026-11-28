"""本人的日常研究工作台和机会证据卡。"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.api.v1.portfolio_risks import Risks
from app.api.v1.research_projects import RequestKey, research_project_errors
from app.api.v1.strategy_versions import EvidenceReviews
from app.application.portfolio_opening import OpeningConflict, OpeningForbidden, OpeningNotFound
from app.application.research_desk import ResearchDeskService
from app.application.research_opportunities import ResearchOpportunities
from app.core.time import now_china
from app.domain.research_opportunities import (
    DailyMarketSnapshot,
    DailyRoutineCreate,
    DailyRoutinePage,
    DailyRoutineRead,
    OpportunityCreate,
    OpportunityDisposition,
    OpportunityPage,
    OpportunityRead,
    OpportunityState,
    ResearchDesk,
    RoutinePhase,
)
from app.infrastructure.wealth_quant.market_environment import (
    read_market_environment,
    refresh_market_environment,
)
from app.infrastructure.wealth_quant.research_market import research_market

router = APIRouter(prefix="/research-opportunities", tags=["research-opportunities"])


def opportunities(reviews: EvidenceReviews, risks: Risks) -> ResearchOpportunities:
    return ResearchOpportunities(reviews, risks)


Opportunities = Annotated[ResearchOpportunities, Depends(opportunities)]


def desk_market(background: BackgroundTasks) -> DailyMarketSnapshot:
    snapshot, refresh = read_market_environment()
    if refresh:
        background.add_task(refresh_market_environment)
    return research_market(snapshot)


DeskMarket = Annotated[DailyMarketSnapshot, Depends(desk_market)]


@contextmanager
def opportunity_errors() -> Iterator[None]:
    with research_project_errors():
        try:
            yield
        except OpeningNotFound as exc:
            raise HTTPException(404, str(exc)) from exc
        except OpeningForbidden as exc:
            raise HTTPException(403, str(exc)) from exc
        except OpeningConflict as exc:
            raise HTTPException(409, str(exc)) from exc


@router.get("/desk", summary="读取市场研究方向、现金结论和本人机会队列")
def get_desk(service: Opportunities, market: DeskMarket) -> ResearchDesk:
    with opportunity_errors():
        now = now_china()
        return ResearchDeskService(service.reviews).read(
            market,
            now,
            partial(service.qualifies, now=now),
        )


@router.get("/routine", summary="查看指定研究阶段保存过的市场和日常结论")
def get_routine(
    reviews: EvidenceReviews,
    phase: RoutinePhase,
    cursor: UUID | None = None,
) -> DailyRoutinePage:
    with opportunity_errors():
        return ResearchDeskService(reviews).history(phase, cursor)


@router.post("/routine", summary="保存当时可用的日常研究结论")
def save_routine(
    payload: DailyRoutineCreate,
    service: Opportunities,
    market: DeskMarket,
    key: RequestKey,
) -> DailyRoutineRead:
    with opportunity_errors():
        now = now_china()
        return ResearchDeskService(service.reviews).log(
            payload,
            market,
            now,
            key,
            partial(service.qualifies, now=now),
        )


@router.get("", summary="按研究阶段分页查看本人证据卡")
def list_opportunities(
    service: Opportunities,
    project_id: UUID | None = None,
    state: OpportunityState | None = None,
    cursor: UUID | None = None,
) -> OpportunityPage:
    with opportunity_errors():
        return service.list(project_id, state, cursor)


@router.post("", status_code=201, summary="冻结一个主策略及其原始机会证据卡")
def create_opportunity(
    payload: OpportunityCreate,
    service: Opportunities,
    market: DeskMarket,
    key: RequestKey,
) -> OpportunityRead:
    with opportunity_errors():
        return service.create(payload, market, now_china(), key)


@router.get("/{identifier}", summary="读取机会、当前审核和不可改写的处置记录")
def get_opportunity(
    identifier: UUID,
    service: Opportunities,
    market: DeskMarket,
    before: Annotated[int | None, Query(ge=1)] = None,
) -> OpportunityRead:
    with opportunity_errors():
        return service.get(identifier, market, now_china(), before)


@router.post("/{identifier}/transitions", summary="复核并保存机会处置")
def transition_opportunity(
    identifier: UUID,
    payload: OpportunityDisposition,
    service: Opportunities,
    market: DeskMarket,
    key: RequestKey,
) -> OpportunityRead:
    with opportunity_errors():
        return service.transition(identifier, payload, market, now_china(), key)
