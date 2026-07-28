from datetime import date, datetime
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.jobs.fx_rates import (
    FxRateDataJobError,
    FxRateDataJobRequest,
    run_fred_fx_data_job,
)
from app.datahub.providers.fred_fx_provider import FredH10FxProvider
from app.db.session import get_db
from app.models import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataJob,
    DataProviderRecord,
    DataQualityResult,
    FxRateRecord,
    IngestionJob,
    User,
)
from app.schemas.datahub import DataJobRead
from app.schemas.market_data import (
    AdjustedDailyBarRead,
    AdjustmentFactorRead,
    DailyBarRead,
    DataQualityResultRead,
    FxRateCreate,
    FxRateRead,
    FxRateSyncRead,
    FxRateSyncRequest,
    IngestionJobRead,
)
from app.services.adjusted_bars import list_adjusted_daily_bars
from app.services.fx_rates import (
    FxRateError,
    list_fx_rates,
    record_fx_rate,
)
from app.services.price_adjustments import PriceAdjustmentError

router = APIRouter(prefix="/market-data")

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=500)]


def get_fred_fx_provider() -> FredH10FxProvider:
    return FredH10FxProvider()


FredFxProvider = Annotated[FredH10FxProvider, Depends(get_fred_fx_provider)]


@router.get(
    "/daily-bars",
    response_model=list[DailyBarRead],
    tags=["market-data"],
    summary="列出日 K 数据",
    description="返回已导入的日 K 数据，可按市场、证券代码和日期范围筛选。",
)
def list_daily_bars(
    db: DbSession,
    market: str,
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    limit: Limit = 200,
) -> list[DailyBarRecord]:
    statement = (
        select(DailyBarRecord)
        .where(DailyBarRecord.market == market, DailyBarRecord.symbol == symbol)
        .order_by(DailyBarRecord.trade_date)
        .limit(limit)
    )
    if start is not None:
        statement = statement.where(DailyBarRecord.trade_date >= start)
    if end is not None:
        statement = statement.where(DailyBarRecord.trade_date <= end)
    return list(db.scalars(statement))


@router.get(
    "/adjusted-bars",
    response_model=list[AdjustedDailyBarRead],
    tags=["market-data"],
    summary="按明确复权口径列出日 K",
    description=(
        "raw 保留真实可成交价格；qfq 以前端区间末日因子为锚；hfq 保留历史累计收益口径。"
        "qfq/hfq 缏少任一交易日因子时整体失败，避免静默混用价格口径。"
    ),
)
def list_adjusted_bars(
    db: DbSession,
    market: str,
    symbol: str,
    mode: Literal["raw", "qfq", "hfq"] = "raw",
    start: date | None = None,
    end: date | None = None,
    known_at_lte: datetime | None = None,
    provider_code: str | None = None,
    factor_snapshot_id: str | None = None,
    factor_release_alias: Literal["research", "production"] = "research",
    limit: Limit = 200,
) -> list[dict[str, object]]:
    try:
        return list_adjusted_daily_bars(
            db,
            market=market,
            symbol=symbol,
            mode=mode,
            start=start,
            end=end,
            known_at_lte=known_at_lte,
            provider_code=provider_code,
            limit=limit,
            settings=get_settings(),
            factor_snapshot_id=factor_snapshot_id,
            factor_release_alias=factor_release_alias,
        )
    except PriceAdjustmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.get(
    "/adjustment-factors",
    response_model=list[AdjustmentFactorRead],
    tags=["market-data"],
    summary="列出时间点复权因子",
    description=(
        "按数据源和交易日返回指定知识截止时间可见的最新复权因子版本，"
        "保留 source_hash 与三时态证据。"
    ),
)
def list_adjustment_factors(
    db: DbSession,
    market: str,
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    known_at_lte: datetime | None = None,
    provider_code: str | None = None,
    limit: Limit = 200,
) -> list[AdjustmentFactorRecord]:
    statement = (
        select(AdjustmentFactorRecord)
        .options(selectinload(AdjustmentFactorRecord.provider))
        .where(
            AdjustmentFactorRecord.market == market,
            AdjustmentFactorRecord.symbol == symbol,
        )
        .order_by(
            AdjustmentFactorRecord.trade_date,
            AdjustmentFactorRecord.known_at,
            AdjustmentFactorRecord.ingested_at,
            AdjustmentFactorRecord.created_at,
        )
    )
    if start is not None:
        statement = statement.where(AdjustmentFactorRecord.trade_date >= start)
    if end is not None:
        statement = statement.where(AdjustmentFactorRecord.trade_date <= end)
    if known_at_lte is not None:
        statement = statement.where(AdjustmentFactorRecord.known_at <= known_at_lte)
    if provider_code is not None:
        statement = statement.join(AdjustmentFactorRecord.provider).where(
            DataProviderRecord.code == provider_code
        )
    latest_versions: dict[tuple[str, date], AdjustmentFactorRecord] = {}
    for factor in db.scalars(statement):
        latest_versions[(factor.provider_id, factor.trade_date)] = factor
    return list(latest_versions.values())[:limit]


@router.get(
    "/fx-rates",
    response_model=list[FxRateRead],
    tags=["market-data"],
    summary="列出版本化 FX 汇率",
    description="按币种对、汇率日期和知识时间返回不可变 FX 汇率版本。",
)
def get_fx_rates(
    current_user: CurrentUser,
    db: DbSession,
    base_currency: str | None = None,
    quote_currency: str | None = None,
    start: date | None = None,
    end: date | None = None,
    limit: Limit = 200,
) -> list[FxRateRecord]:
    _ = current_user
    return list_fx_rates(
        db,
        base_currency=base_currency,
        quote_currency=quote_currency,
        start=start,
        end=end,
        limit=limit,
    )


@router.post(
    "/fx-rates",
    response_model=FxRateRead,
    status_code=status.HTTP_201_CREATED,
    tags=["market-data"],
    summary="保存版本化 FX 汇率",
    description=(
        "保存带来源、知识时间和内容哈希的不可变 FX 汇率版本；相同输入幂等复用，修订值追加新版本。"
    ),
)
def post_fx_rate(
    payload: FxRateCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> FxRateRecord:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有维护 FX 汇率的权限。",
        )
    try:
        record = record_fx_rate(
            db,
            user_id=current_user.id,
            provider_code=payload.provider_code,
            base_currency=payload.base_currency,
            quote_currency=payload.quote_currency,
            rate_date=payload.rate_date,
            rate=payload.rate,
            known_at=payload.known_at,
            source_reference=payload.source_reference,
        )
    except FxRateError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(record)
    return record


@router.post(
    "/fx-rates/sync",
    response_model=FxRateSyncRead,
    status_code=status.HTTP_201_CREATED,
    tags=["market-data"],
    summary="同步官方 FX 历史",
    description=(
        "从 Federal Reserve H.10/FRED 同步 USD/CNY、USD/HKD 与派生 HKD/CNY；"
        "以官方值内容哈希实现幂等和修订追加，并保存任务、质量问题与逐条血缘。"
    ),
)
async def sync_fx_rates(
    payload: FxRateSyncRequest,
    current_user: CurrentUser,
    db: DbSession,
    provider: FredFxProvider,
) -> FxRateSyncRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有同步 FX 汇率的权限。",
        )
    job_code = f"fred-h10-fx-{now_china():%Y%m%d%H%M%S}-{str(uuid4())[:8]}"
    try:
        result = await run_fred_fx_data_job(
            db,
            request=FxRateDataJobRequest(
                user_id=current_user.id,
                job_code=job_code,
                pairs=payload.pairs,
                start=payload.start,
                end=payload.end,
            ),
            provider=provider,
        )
    except FxRateDataJobError as exc:
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"官方 FX 同步失败：{exc}",
        ) from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    db.commit()
    job = db.get(DataJob, result.job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="FX 同步任务完成，但任务记录无法读取。",
        )
    return FxRateSyncRead(
        job=DataJobRead.model_validate(job),
        records_fetched=result.records_fetched,
        records_inserted=result.records_inserted,
        records_reused=result.records_reused,
        quality_issue_count=result.quality_issue_count,
    )


@router.get(
    "/ingestion-jobs",
    response_model=list[IngestionJobRead],
    tags=["market-data"],
    summary="列出导入任务",
    description="返回行情数据导入任务及其数据源元数据。",
)
def list_ingestion_jobs(
    db: DbSession,
    status: str | None = None,
    limit: Limit = 100,
) -> list[IngestionJob]:
    statement = (
        select(IngestionJob)
        .options(selectinload(IngestionJob.provider))
        .order_by(IngestionJob.started_at.desc())
        .limit(limit)
    )
    if status is not None:
        statement = statement.where(IngestionJob.status == status)
    return list(db.scalars(statement))


@router.get(
    "/quality-results",
    response_model=list[DataQualityResultRead],
    tags=["market-data"],
    summary="列出数据质量结果",
    description="返回行情数据质量检查结果。",
)
def list_quality_results(
    db: DbSession,
    severity: str | None = None,
    check_code: str | None = None,
    limit: Limit = 100,
) -> list[DataQualityResult]:
    statement = (
        select(DataQualityResult)
        .options(
            selectinload(DataQualityResult.job).selectinload(IngestionJob.provider),
        )
        .order_by(DataQualityResult.created_at.desc())
        .limit(limit)
    )
    if severity is not None:
        statement = statement.where(DataQualityResult.severity == severity)
    if check_code is not None:
        statement = statement.where(DataQualityResult.check_code == check_code)
    return list(db.scalars(statement))
