from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.models import (
    DailyReview,
    MistakeReview,
    MonthlyReview,
    PerformanceDaily,
    TradeReview,
    User,
)
from app.schemas.review import (
    DailyReviewCreate,
    DailyReviewRead,
    MistakeReviewCreate,
    MistakeReviewRead,
    MonthlyReviewGenerate,
    MonthlyReviewRead,
    PerformanceDailyRead,
    ReviewOverviewRead,
    TradeReviewCreate,
    TradeReviewRead,
)
from app.services.reviews import (
    aggregate_monthly_review,
    build_review_overview,
    create_mistake_review,
    create_or_update_daily_review,
    create_or_update_trade_review,
    list_daily_reviews,
    list_mistake_reviews,
    list_monthly_reviews,
    list_performance_daily,
    list_trade_reviews,
)

router = APIRouter(prefix="/reviews", tags=["reviews"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get(
    "/overview",
    response_model=ReviewOverviewRead,
    summary="查看复盘中心总览",
    description="返回当前用户指定组合在日期区间内的复盘覆盖、绩效摘要和待闭环事项。",
)
def get_review_overview(
    portfolio_id: str,
    start: date,
    end: date,
    current_user: CurrentUser,
    db: DbSession,
) -> dict[str, object]:
    try:
        return build_review_overview(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/daily",
    response_model=list[DailyReviewRead],
    summary="列出每日复盘记录",
    description="返回当前用户的每日复盘记录，按日期倒序排列。",
)
def get_daily_reviews(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[DailyReview]:
    return list_daily_reviews(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/daily",
    response_model=DailyReviewRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建或更新每日复盘记录",
    description="创建或更新当前用户指定组合和日期的每日复盘记录。",
)
def post_daily_review(
    payload: DailyReviewCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> DailyReview:
    review = create_or_update_daily_review(
        db,
        user_id=current_user.id,
        portfolio_id=payload.portfolio_id,
        review_date=payload.review_date,
        market_summary=payload.market_summary,
        discipline_score=payload.discipline_score,
        mood_score=payload.mood_score,
        key_decisions=payload.key_decisions,
        action_items=payload.action_items,
    )
    db.commit()
    db.refresh(review)
    return review


@router.get(
    "/trades",
    response_model=list[TradeReviewRead],
    summary="列出交易复盘",
    description="返回当前用户的交易复盘列表，可按成交 ID 筛选。",
)
def get_trade_reviews(
    current_user: CurrentUser,
    db: DbSession,
    trade_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[TradeReview]:
    return list_trade_reviews(
        db,
        user_id=current_user.id,
        trade_id=trade_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/trades",
    response_model=TradeReviewRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建或更新交易复盘",
    description="创建或更新当前用户某笔成交的交易复盘。",
)
def post_trade_review(
    payload: TradeReviewCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> TradeReview:
    try:
        review = create_or_update_trade_review(
            db,
            user_id=current_user.id,
            trade_id=payload.trade_id,
            review_date=payload.review_date,
            thesis=payload.thesis,
            execution_notes=payload.execution_notes,
            outcome=payload.outcome,
            lessons=payload.lessons,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    db.commit()
    db.refresh(review)
    return review


@router.post(
    "/mistakes",
    response_model=MistakeReviewRead,
    status_code=status.HTTP_201_CREATED,
    summary="创建错误沉淀",
    description="创建当前用户组合下的错误沉淀，可关联交易复盘。",
)
def post_mistake_review(
    payload: MistakeReviewCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> MistakeReview:
    try:
        review = create_mistake_review(
            db,
            user_id=current_user.id,
            portfolio_id=payload.portfolio_id,
            trade_review_id=payload.trade_review_id,
            mistake_type=payload.mistake_type,
            severity=payload.severity,
            description=payload.description,
            root_cause=payload.root_cause,
            prevention=payload.prevention,
            occurred_on=payload.occurred_on,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    db.commit()
    db.refresh(review)
    return review


@router.get(
    "/mistakes",
    response_model=list[MistakeReviewRead],
    summary="列出错误沉淀",
    description="返回当前用户的错误沉淀列表，可按组合筛选。",
)
def get_mistake_reviews(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[MistakeReview]:
    return list_mistake_reviews(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/performance",
    response_model=list[PerformanceDailyRead],
    summary="列出日度绩效",
    description="返回当前用户指定组合的日度绩效和归因明细。",
)
def get_performance_daily(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
    start: date | None = None,
    end: date | None = None,
    attribution_type: str | None = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> list[PerformanceDaily]:
    try:
        return list_performance_daily(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
            attribution_type=attribution_type,
            limit=limit,
            offset=offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/monthly",
    response_model=list[MonthlyReviewRead],
    summary="列出周期总结",
    description="返回当前用户的周期总结列表，可按组合筛选。",
)
def get_monthly_reviews(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[MonthlyReview]:
    return list_monthly_reviews(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/monthly",
    response_model=MonthlyReviewRead,
    status_code=status.HTTP_201_CREATED,
    summary="生成周期总结",
    description="聚合当前用户指定组合的日度绩效和错误沉淀，生成周期总结摘要。",
)
def post_monthly_review(
    payload: MonthlyReviewGenerate,
    current_user: CurrentUser,
    db: DbSession,
) -> MonthlyReview:
    try:
        review = aggregate_monthly_review(
            db,
            user_id=current_user.id,
            portfolio_id=payload.portfolio_id,
            year=payload.year,
            month=payload.month,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    db.commit()
    db.refresh(review)
    return review
