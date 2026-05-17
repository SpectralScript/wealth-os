from dataclasses import dataclass
from datetime import UTC, date, datetime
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
    AshareBootstrapRunRead,
    AshareBootstrapRunRequest,
    AshareBootstrapStatusRead,
    AshareBootstrapStepRead,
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


@dataclass(frozen=True)
class TushareRuntimeConfig:
    token_configured: bool
    base_url: str


BOOTSTRAP_STEPS = [
    ("provider_check", "Provider 检查", None),
    ("cn_a_instruments", "A 股证券主数据", "cn_a_instruments"),
    ("cn_a_trade_calendar", "A 股交易日历", "cn_a_trade_calendar"),
    ("cn_a_daily_bars", "A 股日 K", "cn_a_daily_bars"),
    ("cn_a_adj_factors", "A 股复权因子", "cn_a_adj_factors"),
    ("cn_a_finance_basic", "A 股基础财务", "cn_a_finance_basic"),
]


def get_tushare_runtime_config() -> TushareRuntimeConfig:
    settings = get_settings()
    return TushareRuntimeConfig(
        token_configured=bool(settings.tushare_token),
        base_url=settings.tushare_base_url,
    )


def get_daily_bar_provider() -> DailyBarFetcher:
    return TushareProvider.from_settings(get_settings())


def get_ashare_dataset_provider() -> AshareDatasetFetcher:
    return TushareProvider.from_settings(get_settings())


def ensure_tushare_provider_record(db: Session) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    if provider is None:
        provider = DataProviderRecord(
            code="tushare",
            name="TuShare Pro",
            provider_type="primary",
            config={"markets": ["CN_A"]},
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider

    provider.name = "TuShare Pro"
    provider.provider_type = provider.provider_type or "primary"
    provider.config = {**(provider.config or {}), "markets": ["CN_A"]}
    provider.is_active = True
    db.flush()
    return provider


def upsert_tushare_health(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
) -> DataProviderHealth:
    now = datetime.now(UTC)
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    status_value = "OK" if runtime_config.token_configured else "DEGRADED"
    message = (
        "TuShare token 已配置。"
        if runtime_config.token_configured
        else "TUSHARE_TOKEN 未配置，无法执行真实 TuShare 同步。"
    )
    details = {
        "provider_type": "primary",
        "token_configured": runtime_config.token_configured,
        "base_url": runtime_config.base_url,
    }
    if health is None:
        health = DataProviderHealth(
            provider_code="tushare",
            status=status_value,
            message=message,
            checked_at=now,
            last_success_at=now if runtime_config.token_configured else None,
            last_failure_at=None if runtime_config.token_configured else now,
            failure_reason=None if runtime_config.token_configured else message,
            latency_ms=0,
            details=details,
        )
        db.add(health)
        db.flush()
        return health

    health.status = status_value
    health.message = message
    health.checked_at = now
    health.last_success_at = now if runtime_config.token_configured else health.last_success_at
    health.last_failure_at = None if runtime_config.token_configured else now
    health.failure_reason = None if runtime_config.token_configured else message
    health.latency_ms = 0
    health.details = details
    db.flush()
    return health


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


@router.get(
    "/bootstrap/ashare",
    response_model=AshareBootstrapStatusRead,
    summary="查看 A 股启动数据引导状态",
    description="返回 TuShare 配置状态、provider 注册状态和 A 股基础数据同步步骤。",
)
def get_ashare_bootstrap_status(
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
) -> AshareBootstrapStatusRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    return build_ashare_bootstrap_status(
        db,
        runtime_config=runtime_config,
        provider=provider,
        health=health,
    )


@router.post(
    "/bootstrap/ashare/run",
    response_model=AshareBootstrapRunRead,
    summary="一键执行 A 股启动数据引导",
    description="按 provider 检查、证券主数据、交易日历、日 K、复权因子、基础财务顺序执行同步。",
)
def run_ashare_bootstrap(
    payload: AshareBootstrapRunRequest,
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
    daily_bar_provider: Annotated[DailyBarFetcher, Depends(get_daily_bar_provider)],
    ashare_dataset_provider: Annotated[
        AshareDatasetFetcher,
        Depends(get_ashare_dataset_provider),
    ],
) -> AshareBootstrapRunRead:
    provider = ensure_tushare_provider_record(db)
    health = upsert_tushare_health(db, runtime_config=runtime_config)
    provider_step = AshareBootstrapStepRead(
        step_code="provider_check",
        label="Provider 检查",
        dataset=None,
        status="completed" if runtime_config.token_configured else "blocked",
        message=health.message,
    )
    if not runtime_config.token_configured:
        db.commit()
        return AshareBootstrapRunRead(
            provider_code=provider.code,
            tushare_token_configured=False,
            provider_health=DataProviderHealthRead.model_validate(health),
            steps=[provider_step, *build_pending_bootstrap_steps()],
        )

    steps: list[AshareBootstrapStepRead] = [provider_step]
    for run_payload in build_bootstrap_job_payloads(payload):
        result = run_execute_now_job(
            db,
            payload=run_payload,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        steps.append(
            AshareBootstrapStepRead(
                step_code=run_payload.dataset,
                label=label_for_bootstrap_step(run_payload.dataset),
                dataset=run_payload.dataset,
                status="completed",
                job_id=result.job_id,
                records_fetched=result.records_fetched,
                records_inserted=result.records_inserted,
                records_updated=result.records_updated,
            )
        )
    db.commit()
    db.refresh(health)
    return AshareBootstrapRunRead(
        provider_code=provider.code,
        tushare_token_configured=True,
        provider_health=DataProviderHealthRead.model_validate(health),
        steps=steps,
    )


def build_ashare_bootstrap_status(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
    provider: DataProviderRecord | None,
    health: DataProviderHealth | None,
) -> AshareBootstrapStatusRead:
    return AshareBootstrapStatusRead(
        provider_code="tushare",
        provider_registered=provider is not None,
        provider_active=bool(provider and provider.is_active),
        provider_ready=bool(provider and provider.is_active and runtime_config.token_configured),
        tushare_token_configured=runtime_config.token_configured,
        tushare_base_url=runtime_config.base_url,
        provider_health=DataProviderHealthRead.model_validate(health) if health else None,
        steps=build_bootstrap_status_steps(
            db,
            provider=provider,
            runtime_config=runtime_config,
            health=health,
        ),
    )


def build_bootstrap_status_steps(
    db: Session,
    *,
    provider: DataProviderRecord | None,
    runtime_config: TushareRuntimeConfig,
    health: DataProviderHealth | None,
) -> list[AshareBootstrapStepRead]:
    steps: list[AshareBootstrapStepRead] = []
    for step_code, label, dataset in BOOTSTRAP_STEPS:
        if dataset is None:
            if provider is None or not provider.is_active:
                provider_status = "pending"
                message = "等待注册并启用 TuShare provider。"
            elif not runtime_config.token_configured:
                provider_status = "blocked"
                message = "TUSHARE_TOKEN 未配置。"
            else:
                provider_status = "completed"
                message = (
                    health.message if health and health.message else "TuShare provider 已就绪。"
                )
            steps.append(
                AshareBootstrapStepRead(
                    step_code=step_code,
                    label=label,
                    dataset=None,
                    status=provider_status,
                    message=message,
                )
            )
            continue
        latest_job = db.scalar(
            select(DataJob)
            .where(DataJob.provider_code == "tushare", DataJob.dataset == dataset)
            .order_by(DataJob.created_at.desc())
            .limit(1)
        )
        steps.append(step_from_latest_job(step_code=step_code, label=label, job=latest_job))
    return steps


def step_from_latest_job(
    *,
    step_code: str,
    label: str,
    job: DataJob | None,
) -> AshareBootstrapStepRead:
    if job is None:
        return AshareBootstrapStepRead(
            step_code=step_code,
            label=label,
            dataset=step_code,
            status="pending",
        )
    return AshareBootstrapStepRead(
        step_code=step_code,
        label=label,
        dataset=job.dataset,
        status=job.status,
        job_id=job.id,
        records_fetched=job.records_fetched,
        records_inserted=job.records_inserted,
        records_updated=job.records_updated,
        message=job.error_message,
    )


def build_pending_bootstrap_steps() -> list[AshareBootstrapStepRead]:
    return [
        AshareBootstrapStepRead(
            step_code=step_code,
            label=label,
            dataset=dataset,
            status="blocked",
            message="等待 TUSHARE_TOKEN 配置。",
        )
        for step_code, label, dataset in BOOTSTRAP_STEPS[1:]
    ]


def build_bootstrap_job_payloads(
    payload: AshareBootstrapRunRequest,
) -> list[DataJobRunRequest]:
    symbols = payload.symbols
    date_params: dict[str, object] = {
        "start": payload.start.isoformat(),
        "end": payload.end.isoformat(),
    }
    return [
        DataJobRunRequest(
            job_code="bootstrap_cn_a_instruments_sync",
            provider_code="tushare",
            dataset="cn_a_instruments",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_trade_calendar_sync",
            provider_code="tushare",
            dataset="cn_a_trade_calendar",
            market="CN_A",
            symbols=[],
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_daily_bars_sync",
            provider_code="tushare",
            dataset="cn_a_daily_bars",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_adj_factors_sync",
            provider_code="tushare",
            dataset="cn_a_adj_factors",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=date_params,
        ),
        DataJobRunRequest(
            job_code="bootstrap_cn_a_finance_basic_sync",
            provider_code="tushare",
            dataset="cn_a_finance_basic",
            market="CN_A",
            symbols=symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params={},
        ),
    ]


def label_for_bootstrap_step(dataset: str) -> str:
    for step_code, label, _dataset in BOOTSTRAP_STEPS:
        if step_code == dataset:
            return label
    return dataset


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
