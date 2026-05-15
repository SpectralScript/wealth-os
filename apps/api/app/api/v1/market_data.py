from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.session import get_db
from app.models import DailyBarRecord, DataQualityResult, IngestionJob
from app.schemas.market_data import DailyBarRead, DataQualityResultRead, IngestionJobRead

router = APIRouter(prefix="/market-data")

DbSession = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=500)]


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
