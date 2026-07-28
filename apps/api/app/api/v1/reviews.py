from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.review_workspace import (
    ReviewWorkspacePortfolioNotFoundError,
    query_review_workspace_overview,
)
from app.application.reviews import (
    LedgerSnapshotError,
    PerformanceRebuildError,
    capture_ledger_snapshot_use_case,
    create_mistake_review_use_case,
    generate_monthly_review_use_case,
    query_daily_reviews,
    query_ledger_snapshots,
    query_mistake_reviews,
    query_monthly_reviews,
    query_performance_analytics,
    query_performance_daily,
    query_review_overview,
    query_trade_reviews,
    rebuild_performance_daily_use_case,
    save_daily_review_use_case,
    save_trade_review_use_case,
)
from app.db.session import get_db
from app.models import User
from app.schemas.review import (
    DailyReviewCreate,
    DailyReviewRead,
    LedgerSnapshotCapture,
    LedgerSnapshotRead,
    MistakeReviewCreate,
    MistakeReviewRead,
    MonthlyReviewGenerate,
    MonthlyReviewRead,
    PerformanceAnalyticsRead,
    PerformanceDailyRead,
    PerformanceDailyRebuild,
    ReviewOverviewRead,
    ReviewWorkspaceOverviewRead,
    TradeReviewCreate,
    TradeReviewRead,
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
) -> ReviewOverviewRead:
    try:
        return query_review_overview(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/workspace-overview",
    response_model=ReviewWorkspaceOverviewRead,
    summary="查看复盘工作区投影",
    description="按总览、每日复盘、交易归因或绩效工作区返回有界首屏 read model。",
)
def get_review_workspace_overview(
    start: date,
    end: date,
    analytics_start: date,
    analytics_end: date,
    current_user: CurrentUser,
    db: DbSession,
    workspace: Literal["overview", "journal", "trades", "performance"] = "overview",
    portfolio_id: str | None = None,
    initial_trade_id: str | None = None,
) -> ReviewWorkspaceOverviewRead:
    try:
        return query_review_workspace_overview(
            db,
            user_id=current_user.id,
            workspace=workspace,
            portfolio_id=portfolio_id,
            initial_trade_id=initial_trade_id,
            start=start,
            end=end,
            analytics_start=analytics_start,
            analytics_end=analytics_end,
        )
    except ReviewWorkspacePortfolioNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到组合。") from exc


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
) -> list[DailyReviewRead]:
    return query_daily_reviews(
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
) -> DailyReviewRead:
    return save_daily_review_use_case(db, user_id=current_user.id, payload=payload)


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
) -> list[TradeReviewRead]:
    return query_trade_reviews(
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
) -> TradeReviewRead:
    try:
        return save_trade_review_use_case(db, user_id=current_user.id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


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
) -> MistakeReviewRead:
    try:
        return create_mistake_review_use_case(db, user_id=current_user.id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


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
) -> list[MistakeReviewRead]:
    return query_mistake_reviews(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/performance/ledger-snapshots",
    response_model=list[LedgerSnapshotRead],
    summary="列出每日组合账本快照",
    description="按日期和代次返回不可变的账户、持仓和批次快照摘要。",
)
def get_performance_ledger_snapshots(
    portfolio_id: str,
    current_user: CurrentUser,
    db: DbSession,
    limit: Limit = 100,
    offset: Offset = 0,
) -> list[LedgerSnapshotRead]:
    try:
        return query_ledger_snapshots(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            limit=limit,
            offset=offset,
        )
    except LedgerSnapshotError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/performance/ledger-snapshots/capture",
    response_model=LedgerSnapshotRead,
    summary="生成当日组合账本快照",
    description="从当前账户、持仓和 FIFO 批次生成不可变快照；禁止把当前状态写成历史日期。",
)
def post_performance_ledger_snapshot(
    payload: LedgerSnapshotCapture,
    current_user: CurrentUser,
    db: DbSession,
) -> LedgerSnapshotRead:
    try:
        return capture_ledger_snapshot_use_case(db, user_id=current_user.id, payload=payload)
    except LedgerSnapshotError as exc:
        error_status = (
            status.HTTP_404_NOT_FOUND if str(exc) == "未找到组合。" else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=error_status, detail=str(exc)) from exc


@router.get(
    "/performance/analytics",
    response_model=PerformanceAnalyticsRead,
    summary="分析组合绩效时间序列",
    description=(
        "从已对账日度绩效计算现金流调整 TWR、年化波动率、回撤，以及投资政策基准的超额收益。"
    ),
)
def get_performance_analytics(
    portfolio_id: str,
    start: date,
    end: date,
    current_user: CurrentUser,
    db: DbSession,
) -> PerformanceAnalyticsRead:
    try:
        return query_performance_analytics(
            db,
            user_id=current_user.id,
            portfolio_id=portfolio_id,
            start=start,
            end=end,
        )
    except ValueError as exc:
        error_status = (
            status.HTTP_404_NOT_FOUND if str(exc) == "未找到组合。" else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=error_status, detail=str(exc)) from exc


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
) -> list[PerformanceDailyRead]:
    try:
        return query_performance_daily(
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


@router.post(
    "/performance/rebuild",
    response_model=PerformanceDailyRead,
    summary="从收盘行情和账本重建日度绩效",
    description=(
        "当日会先冻结账本快照；历史日期必须已有对应快照。"
        "行情默认冻结当前 production Release，也可显式指定其 Snapshot。"
        "成交现金、资金流水、持仓和正式收盘价必须完整对账。"
    ),
)
def post_performance_daily_rebuild(
    payload: PerformanceDailyRebuild,
    current_user: CurrentUser,
    db: DbSession,
) -> PerformanceDailyRead:
    try:
        return rebuild_performance_daily_use_case(db, user_id=current_user.id, payload=payload)
    except PerformanceRebuildError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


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
) -> list[MonthlyReviewRead]:
    return query_monthly_reviews(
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
) -> MonthlyReviewRead:
    try:
        return generate_monthly_review_use_case(db, user_id=current_user.id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
