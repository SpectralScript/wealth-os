from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import get_settings
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
    AshareDatasetJobRequest,
    AshareDatasetJobResult,
    run_ashare_dataset_job,
)
from app.datahub.jobs.daily_bars import (
    DailyBarDataJobRequest,
    DailyBarDataJobResult,
    DailyBarFetcher,
    run_daily_bar_data_job,
)
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import run_provider_health_check
from app.db.session import get_db
from app.models import (
    DataJob,
    DataLineageEvent,
    DataProviderHealth,
    DataProviderRecord,
    DataQualityIssue,
    User,
)
from app.schemas.datahub import (
    DataJobRead,
    DataJobRunRequest,
    DataLineageEventRead,
    DataProviderHealthRead,
    DataProviderWithHealthRead,
    DataQualityIssueRead,
)

router = APIRouter(prefix="/data", tags=["data"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=500)]


def get_daily_bar_provider() -> DailyBarFetcher:
    return TushareProvider.from_settings(get_settings())


def get_ashare_dataset_provider() -> AshareDatasetFetcher:
    return TushareProvider.from_settings(get_settings())


@router.get(
    "/providers",
    response_model=list[DataProviderWithHealthRead],
    summary="列出数据源",
    description="返回数据源注册信息和最近一次健康检查结果。",
)
def list_data_providers(
    current_user: CurrentUser,
    db: DbSession,
    enabled: bool | None = None,
) -> list[DataProviderWithHealthRead]:
    statement = select(DataProviderRecord).order_by(DataProviderRecord.code)
    if enabled is not None:
        statement = statement.where(DataProviderRecord.is_active.is_(enabled))
    providers = list(db.scalars(statement))
    health_by_provider = {
        health.provider_code: health
        for health in db.scalars(select(DataProviderHealth)).all()
    }
    return [
        DataProviderWithHealthRead(
            id=provider.id,
            code=provider.code,
            name=provider.name,
            provider_type=provider.provider_type,
            config=provider.config,
            is_active=provider.is_active,
            health=(
                DataProviderHealthRead.model_validate(health_by_provider[provider.code])
                if provider.code in health_by_provider
                else None
            ),
        )
        for provider in providers
    ]


@router.post(
    "/providers/{code}/health-check",
    response_model=DataProviderHealthRead,
    summary="执行数据源健康检查",
    description="对已注册数据源执行轻量健康检查并保存结果。",
)
def post_provider_health_check(
    code: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProviderHealthRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == code))
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")

    health = run_provider_health_check(db, provider=provider)
    db.commit()
    db.refresh(health)
    return DataProviderHealthRead.model_validate(health)


@router.get(
    "/jobs",
    response_model=list[DataJobRead],
    summary="列出数据任务",
    description="返回 DataHub 任务，可按状态、数据集和数据源筛选。",
)
def list_data_jobs(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    limit: Limit = 100,
) -> list[DataJob]:
    statement = select(DataJob).order_by(DataJob.created_at.desc()).limit(limit)
    if provider_code is not None:
        statement = statement.where(DataJob.provider_code == provider_code)
    if dataset is not None:
        statement = statement.where(DataJob.dataset == dataset)
    if status_filter is not None:
        statement = statement.where(DataJob.status == status_filter)
    return list(db.scalars(statement))


@router.post(
    "/jobs/run",
    response_model=DataJobRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="创建数据任务",
    description="创建一个等待执行的数据任务，后续由 worker 或 CLI 消费。",
)
def run_data_job(
    payload: DataJobRunRequest,
    current_user: CurrentUser,
    db: DbSession,
    daily_bar_provider: Annotated[DailyBarFetcher, Depends(get_daily_bar_provider)],
    ashare_dataset_provider: Annotated[
        AshareDatasetFetcher,
        Depends(get_ashare_dataset_provider),
    ],
) -> DataJobRead:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == payload.provider_code)
    )
    if provider is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据源。")
    if not provider.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="数据源未启用。")

    if payload.execute_now:
        if payload.provider_code != "tushare":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="当前只支持立即执行 tushare A 股数据任务。",
            )
        run_result = run_execute_now_job(
            db,
            payload=payload,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        return load_executed_job(db, run_result.job_id)

    job = DataJob(
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market,
        symbols=payload.symbols,
        job_type=payload.job_type,
        status="queued",
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params=payload.params,
        lineage={"created_by": current_user.id},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return DataJobRead.model_validate(job)


def parse_data_job_date_param(params: dict[str, object], key: str) -> date:
    value = params.get(key)
    if not isinstance(value, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
        )
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
        ) from exc


def run_async_daily_bar_job(
    db: Session,
    *,
    request: DailyBarDataJobRequest,
    provider: DailyBarFetcher,
) -> DailyBarDataJobResult:
    import asyncio

    return asyncio.run(run_daily_bar_data_job(db, request=request, provider=provider))


def run_execute_now_job(
    db: Session,
    *,
    payload: DataJobRunRequest,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> DailyBarDataJobResult | AshareDatasetJobResult:
    if payload.dataset == "cn_a_daily_bars":
        start = parse_data_job_date_param(payload.params, "start")
        end = parse_data_job_date_param(payload.params, "end")
        run_result = run_async_daily_bar_job(
            db,
            request=DailyBarDataJobRequest(
                job_code=payload.job_code,
                provider_code=payload.provider_code,
                market=payload.market or "CN_A",
                symbols=payload.symbols,
                start=start,
                end=end,
            ),
            provider=daily_bar_provider,
        )
        db.commit()
        return run_result

    supported_datasets = {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_adj_factors",
        "cn_a_finance_basic",
    }
    if payload.dataset not in supported_datasets:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="当前只支持立即执行 A 股 DataHub 数据任务。",
        )

    request = AshareDatasetJobRequest(
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market or "CN_A",
        symbols=payload.symbols,
        start=parse_optional_data_job_date_param(payload.params, "start"),
        end=parse_optional_data_job_date_param(payload.params, "end"),
    )
    try:
        import asyncio

        ashare_run_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=ashare_dataset_provider,
            )
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    db.commit()
    return ashare_run_result


def parse_optional_data_job_date_param(params: dict[str, object], key: str) -> date | None:
    if key not in params:
        return None
    return parse_data_job_date_param(params, key)


def load_executed_job(db: Session, job_id: str) -> DataJobRead:
    job = db.get(DataJob, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="数据任务执行后未找到任务记录。",
        )
    db.refresh(job)
    return DataJobRead.model_validate(job)


@router.get(
    "/quality/issues",
    response_model=list[DataQualityIssueRead],
    summary="列出数据质量问题",
    description="返回 DataHub 质量问题，可按状态、严重级别、数据集和证券筛选。",
)
def list_quality_issues(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: str | None = None,
    severity: str | None = None,
    dataset: str | None = None,
    symbol: str | None = None,
    limit: Limit = 100,
) -> list[DataQualityIssue]:
    statement = select(DataQualityIssue).order_by(DataQualityIssue.created_at.desc()).limit(limit)
    if status_filter is not None:
        statement = statement.where(DataQualityIssue.status == status_filter)
    if severity is not None:
        statement = statement.where(DataQualityIssue.severity == severity)
    if dataset is not None:
        statement = statement.where(DataQualityIssue.dataset == dataset)
    if symbol is not None:
        statement = statement.where(DataQualityIssue.symbol == symbol)
    return list(db.scalars(statement))


@router.post(
    "/quality/issues/{issue_id}/resolve",
    response_model=DataQualityIssueRead,
    summary="解决数据质量问题",
    description="将数据质量问题标记为已解决，并记录处理人和处理时间。",
)
def resolve_quality_issue(
    issue_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataQualityIssueRead:
    issue = db.get(DataQualityIssue, issue_id)
    if issue is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据质量问题。")
    issue.status = "RESOLVED"
    issue.resolved_by = current_user.id
    issue.resolved_at = datetime.now().astimezone()
    db.commit()
    db.refresh(issue)
    return DataQualityIssueRead.model_validate(issue)


@router.get(
    "/lineage",
    response_model=list[DataLineageEventRead],
    summary="列出数据血缘事件",
    description="返回 DataHub 数据血缘记录，可按数据集、数据源和目标表筛选。",
)
def list_lineage_events(
    current_user: CurrentUser,
    db: DbSession,
    dataset: str | None = None,
    source_provider: str | None = None,
    target_table: str | None = None,
    limit: Limit = 100,
) -> list[DataLineageEvent]:
    statement = select(DataLineageEvent).order_by(DataLineageEvent.created_at.desc()).limit(limit)
    if dataset is not None:
        statement = statement.where(DataLineageEvent.dataset == dataset)
    if source_provider is not None:
        statement = statement.where(DataLineageEvent.source_provider == source_provider)
    if target_table is not None:
        statement = statement.where(DataLineageEvent.target_table == target_table)
    return list(db.scalars(statement))
