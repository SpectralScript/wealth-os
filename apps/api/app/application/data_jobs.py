import asyncio
from datetime import date, datetime
from typing import Literal, cast

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.application.data_products import (
    DataProductError,
    create_pipeline_run_record,
)
from app.core.config import get_settings
from app.datahub.adapters.registry import STOCK_RESEARCH_ADAPTER_REGISTRY
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
    AshareDatasetJobRequest,
    AshareDatasetJobResult,
    run_ashare_dataset_job,
)
from app.datahub.jobs.daily_bars import DailyBarFetcher
from app.datahub.jobs.trading_statuses import (
    TRADING_STATUS_DATASET_CODE,
    TradingStatusDataJobError,
    TradingStatusDataJobRequest,
    TradingStatusDataJobResult,
    TradingStatusFetcher,
    run_trading_status_data_job,
)
from app.datahub.registry import build_provider_client
from app.jobs.types import JobStatus, JobType
from app.models import DataJob, DataProviderRecord, JobRun
from app.schemas.data_products import DataPipelineRunCreate
from app.schemas.datahub import (
    DataJobRead,
    DataJobRunRequest,
    DataJobSummaryRead,
    DataJobWorkbenchRead,
)
from app.schemas.job import JobRunRead
from app.services.jobs import claim_job, complete_job, create_job, fail_job


class DataJobCommandError(Exception):
    """数据任务命令不满足应用层约束。"""

    def __init__(
        self,
        detail: str | dict[str, str],
        *,
        error_code: str,
    ) -> None:
        super().__init__(detail if isinstance(detail, str) else detail.get("message", ""))
        self.detail = detail
        self.error_code = error_code


def run_data_job_use_case(
    db: Session,
    *,
    payload: DataJobRunRequest,
    user_id: str,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> DataJobRead:
    provider = db.scalar(
        select(DataProviderRecord).where(DataProviderRecord.code == payload.provider_code)
    )
    if provider is None:
        raise DataJobCommandError("未找到数据源。", error_code="provider_not_found")
    if not provider.is_active:
        raise DataJobCommandError("数据源未启用。", error_code="provider_inactive")

    if payload.dataset == "cn_a_daily_bars":
        return run_daily_bar_pipeline_compatibility(
            db,
            payload=payload,
            user_id=user_id,
        )

    if payload.execute_now:
        if payload.provider_code not in {"akshare", "tushare"}:
            raise DataJobCommandError(
                "当前只支持立即执行 tushare 或 akshare A 股数据任务。",
                error_code="unsupported_provider",
            )
        daily_bar_provider, ashare_dataset_provider = resolve_execute_now_providers(
            provider,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        execution = start_data_job_execution(db, user_id=user_id, payload=payload)
        try:
            run_result = run_execute_now_job(
                db,
                payload=payload,
                user_id=user_id,
                daily_bar_provider=daily_bar_provider,
                ashare_dataset_provider=ashare_dataset_provider,
            )
            data_job = load_executed_job(db, run_result.job_id)
            execution = complete_data_job_execution(db, execution=execution, data_job=data_job)
            return project_data_job(data_job, execution=execution)
        except Exception as exc:
            fail_data_job_execution(db, execution_id=execution.id, error=exc)
            raise

    queued_params, queued_lineage = build_queued_job_params_and_lineage(
        payload,
        created_by=user_id,
    )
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
        params=queued_params,
        lineage=queued_lineage,
    )
    db.add(job)
    db.flush()
    execution = create_job(
        db,
        owner_user_id=user_id,
        job_type=JobType.DATA_SYNC,
        payload=payload.model_dump(mode="json"),
        queue=get_settings().celery_data_queue,
    ).job
    execution.domain_run_id = job.id
    db.commit()
    db.refresh(job)
    db.refresh(execution)
    return project_data_job(job, execution=execution)


def start_data_job_execution(
    db: Session,
    *,
    user_id: str,
    payload: DataJobRunRequest,
) -> JobRun:
    execution = create_job(
        db,
        owner_user_id=user_id,
        job_type=JobType.DATA_SYNC,
        payload=payload.model_dump(mode="json"),
        queue=get_settings().celery_data_queue,
    ).job
    claimed = claim_job(db, execution.id, step_name="sync_data")
    if claimed is None:
        raise DataJobCommandError(
            "数据任务执行状态创建失败。",
            error_code="execution_state_invalid",
        )
    db.commit()
    db.refresh(claimed)
    return claimed


def complete_data_job_execution(
    db: Session,
    *,
    execution: JobRun,
    data_job: DataJob,
) -> JobRun:
    result = DataJobRead.model_validate(data_job).model_dump(mode="json")
    complete_job(
        db,
        execution,
        result=result,
        domain_run_id=data_job.id,
    )
    db.commit()
    db.refresh(execution)
    return execution


def fail_data_job_execution(
    db: Session,
    *,
    execution_id: str,
    error: Exception,
) -> None:
    db.rollback()
    execution = db.get(JobRun, execution_id)
    if execution is None or JobStatus(execution.status) in {
        JobStatus.CANCELLED,
        JobStatus.FAILED,
        JobStatus.SUCCEEDED,
        JobStatus.TIMED_OUT,
    }:
        return
    error_code = error.error_code if isinstance(error, DataJobCommandError) else "data_sync_failed"
    fail_job(
        db,
        execution,
        error_code=error_code,
        error_message=str(error) or "数据同步任务执行失败。",
    )
    db.commit()


def project_data_job(
    data_job: DataJob,
    *,
    execution: JobRun | None,
) -> DataJobRead:
    return DataJobRead.model_validate(data_job).model_copy(
        update={
            "execution": JobRunRead.model_validate(execution) if execution is not None else None
        }
    )


def project_data_jobs_with_executions(
    db: Session,
    data_jobs: list[DataJob],
    *,
    user_id: str,
) -> list[DataJobRead]:
    execution_domain_ids = [job.pipeline_run_id or job.id for job in data_jobs]
    if not execution_domain_ids:
        return []
    executions = db.scalars(
        select(JobRun)
        .options(selectinload(JobRun.steps))
        .where(
            JobRun.job_type == JobType.DATA_SYNC.value,
            JobRun.owner_user_id == user_id,
            JobRun.domain_run_id.in_(execution_domain_ids),
        )
        .order_by(JobRun.created_at.desc())
    )
    execution_by_domain_id: dict[str, JobRun] = {}
    for execution in executions:
        if execution.domain_run_id is not None:
            execution_by_domain_id.setdefault(execution.domain_run_id, execution)
    return [
        project_data_job(
            job,
            execution=execution_by_domain_id.get(job.pipeline_run_id or job.id),
        )
        for job in data_jobs
    ]


def run_daily_bar_pipeline_compatibility(
    db: Session,
    *,
    payload: DataJobRunRequest,
    user_id: str,
) -> DataJobRead:
    """将旧日线任务命令映射到统一异步数据产品 Pipeline。"""

    if payload.provider_code not in {"tushare", "akshare"}:
        raise DataJobCommandError(
            "A 股日线数据产品当前只支持 tushare 或 akshare。",
            error_code="unsupported_provider",
        )
    provider_code = cast(Literal["tushare", "akshare"], payload.provider_code)
    try:
        pipeline_payload = DataPipelineRunCreate(
            mode="backfill",
            provider_code=provider_code,
            start=parse_daily_bar_compatibility_date(payload.params, "start"),
            end=parse_daily_bar_compatibility_date(payload.params, "end"),
            symbols=payload.symbols,
            release_alias="research",
            release_reason=f"兼容旧数据任务 {payload.job_code} 的日线同步",
        )
        creation = create_pipeline_run_record(
            db,
            product_code=payload.dataset,
            payload=pipeline_payload,
            user_id=user_id,
            idempotency_key=None,
        )
    except DataProductError as exc:
        raise DataJobCommandError(str(exc), error_code="invalid_payload") from exc

    params = {
        **payload.params,
        "execution_mode": "data_product_pipeline",
        "legacy_execute_now_requested": payload.execute_now,
    }
    data_job = DataJob(
        pipeline_run_id=creation.run.id,
        job_code=payload.job_code,
        provider_code=payload.provider_code,
        dataset=payload.dataset,
        market=payload.market or "CN_A",
        symbols=payload.symbols,
        job_type=payload.job_type,
        status="queued",
        records_fetched=0,
        records_inserted=0,
        records_updated=0,
        records_failed=0,
        params=params,
        lineage={
            "created_by": user_id,
            "pipeline_run_id": creation.run.id,
            "job_run_id": creation.job.id,
            "release_alias": creation.run.release_alias,
            "compatibility_adapter": "data_job.cn_a_daily_bars.v1",
        },
    )
    db.add(data_job)
    db.commit()
    db.refresh(data_job)
    db.refresh(creation.job)
    return project_data_job(data_job, execution=creation.job)


def build_queued_job_params_and_lineage(
    payload: DataJobRunRequest,
    *,
    created_by: str,
) -> tuple[dict[str, object], dict[str, object]]:
    params = dict(payload.params)
    lineage: dict[str, object] = {"created_by": created_by}
    if payload.job_type != "raw_fetch":
        return params, lineage

    provider_apis = provider_apis_for_raw_payload(payload)
    if provider_apis:
        lineage["provider_api"] = provider_apis[0]
        lineage["provider_apis"] = provider_apis
    first_symbol = payload.symbols[0] if payload.symbols else None
    if first_symbol:
        apply_symbol_params(
            params,
            dataset=payload.dataset,
            provider_code=payload.provider_code,
            provider_api=provider_apis[0] if provider_apis else None,
            symbol=first_symbol,
        )
    lineage["provider_params_source"] = "derived_from_job_payload"
    return params, lineage


def provider_apis_for_raw_payload(payload: DataJobRunRequest) -> list[str]:
    adapter = STOCK_RESEARCH_ADAPTER_REGISTRY.get(payload.dataset)
    provider_api_names = adapter.provider_apis.get(payload.provider_code) if adapter else None
    if not provider_api_names:
        return []
    return [api for api in provider_api_names.split("/") if api]


def apply_symbol_params(
    params: dict[str, object],
    *,
    dataset: str,
    provider_code: str,
    provider_api: str | None,
    symbol: str,
) -> None:
    if provider_code == "tushare":
        if dataset in {"cn_index_daily_bars", "cn_index_weights"}:
            params.setdefault("index_code", normalize_provider_symbol(symbol, keep_suffix=True))
            return
        if dataset in {"cn_etf_tracking_index", "cn_sw_industry_membership"}:
            params.setdefault("ts_code", normalize_provider_symbol(symbol, keep_suffix=True))
            return
        if dataset.startswith("cn_a_") or dataset in {
            "cn_stock_announcements",
            "cn_a_money_flow",
            "cn_a_dragon_tiger",
            "cn_a_block_trades",
        }:
            params.setdefault("ts_code", normalize_provider_symbol(symbol, keep_suffix=True))
        return

    if provider_code == "akshare" and provider_api in {
        "index_zh_a_hist",
        "stock_news_em",
        "stock_notice_report",
        "stock_zh_a_hist",
        "stock_zh_a_daily",
        "stock_financial_analysis_indicator",
    }:
        params.setdefault("symbol", normalize_provider_symbol(symbol, keep_suffix=False))


def normalize_provider_symbol(symbol: str, *, keep_suffix: bool) -> str:
    normalized = symbol.strip().upper()
    if keep_suffix:
        return normalized
    return normalized.split(".", maxsplit=1)[0]


def resolve_execute_now_providers(
    provider: DataProviderRecord,
    *,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> tuple[DailyBarFetcher, AshareDatasetFetcher]:
    if provider.code == "tushare" and not provider_has_saved_tushare_token(provider):
        return daily_bar_provider, ashare_dataset_provider

    provider_client = build_provider_client(provider)
    if provider_client is None:
        raise DataJobCommandError(
            "当前数据源暂无可执行适配器。",
            error_code="adapter_unavailable",
        )
    return cast(DailyBarFetcher, provider_client), cast(AshareDatasetFetcher, provider_client)


def provider_has_saved_tushare_token(provider: DataProviderRecord) -> bool:
    if provider.code != "tushare":
        return False
    token = (provider.config or {}).get("api_token")
    return isinstance(token, str) and bool(token.strip())


def parse_data_job_date_param(params: dict[str, object], key: str) -> date:
    value = params.get(key)
    if not isinstance(value, str):
        raise DataJobCommandError(
            f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
            error_code="invalid_payload",
        )
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise DataJobCommandError(
            f"params.{key} 必须是 YYYY-MM-DD 日期字符串。",
            error_code="invalid_payload",
        ) from exc


def parse_daily_bar_compatibility_date(
    params: dict[str, object],
    key: Literal["start", "end"],
) -> date:
    if key not in params and "trade_date" in params:
        return parse_data_job_date_param(params, "trade_date")
    return parse_data_job_date_param(params, key)


def run_execute_now_job(
    db: Session,
    *,
    payload: DataJobRunRequest,
    user_id: str | None,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
) -> AshareDatasetJobResult | TradingStatusDataJobResult:
    tushare_only_datasets = {
        "cn_a_corporate_actions",
        "cn_a_trading_statuses",
    }
    if payload.dataset in tushare_only_datasets and payload.provider_code != "tushare":
        raise DataJobCommandError(
            "A 股公司行动与停复牌状态当前仅支持通过 TuShare Pro 立即同步。",
            error_code="unsupported_provider",
        )
    if payload.dataset == TRADING_STATUS_DATASET_CODE:
        try:
            trading_status_result = asyncio.run(
                run_trading_status_data_job(
                    db,
                    request=TradingStatusDataJobRequest(
                        user_id=user_id,
                        job_code=payload.job_code,
                        start=parse_data_job_date_param(payload.params, "start"),
                        end=parse_data_job_date_param(payload.params, "end"),
                    ),
                    provider=cast(TradingStatusFetcher, ashare_dataset_provider),
                )
            )
        except TradingStatusDataJobError as exc:
            db.commit()
            raise DataJobCommandError(
                {"message": str(exc), "job_id": exc.job_id},
                error_code="invalid_payload",
            ) from exc
        db.commit()
        return trading_status_result

    supported_datasets = {
        "cn_a_instruments",
        "cn_a_trade_calendar",
        "cn_a_adj_factors",
        "cn_a_corporate_actions",
        "cn_a_finance_basic",
    }
    if payload.dataset not in supported_datasets:
        raise DataJobCommandError(
            "当前只支持立即执行 A 股 DataHub 数据任务。",
            error_code="unsupported_dataset",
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
        ashare_run_result = asyncio.run(
            run_ashare_dataset_job(
                db,
                request=request,
                provider=ashare_dataset_provider,
            )
        )
    except ValueError as exc:
        raise DataJobCommandError(str(exc), error_code="invalid_payload") from exc
    db.commit()
    return ashare_run_result


def parse_optional_data_job_date_param(
    params: dict[str, object],
    key: str,
) -> date | None:
    if key not in params:
        return None
    return parse_data_job_date_param(params, key)


def load_executed_job(db: Session, job_id: str) -> DataJob:
    job = db.get(DataJob, job_id)
    if job is None:
        raise DataJobCommandError(
            "数据任务执行后未找到任务记录。",
            error_code="result_not_found",
        )
    db.refresh(job)
    return job


def query_data_jobs(
    db: Session,
    *,
    user_id: str,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    limit: int,
) -> list[DataJobRead]:
    statement = select(DataJob).order_by(DataJob.created_at.desc()).limit(limit)
    if provider_code is not None:
        statement = statement.where(DataJob.provider_code == provider_code)
    if dataset is not None:
        statement = statement.where(DataJob.dataset == dataset)
    if status_filter is not None:
        statement = statement.where(DataJob.status == status_filter)
    return project_data_jobs_with_executions(
        db,
        list(db.scalars(statement)),
        user_id=user_id,
    )


def query_data_job_workbench(
    db: Session,
    *,
    user_id: str,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    job_type: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> DataJobWorkbenchRead:
    conditions = build_data_job_workbench_conditions(
        provider_code=provider_code,
        dataset=dataset,
        status_filter=status_filter,
        job_type=job_type,
        search=search,
    )

    total_statement = select(func.count(DataJob.id))
    items_statement = (
        select(DataJob).order_by(DataJob.created_at.desc()).limit(limit).offset(offset)
    )
    if conditions:
        total_statement = total_statement.where(*conditions)
        items_statement = items_statement.where(*conditions)

    total = db.scalar(total_statement) or 0
    items = list(db.scalars(items_statement))

    summary_statement = select(
        func.coalesce(
            func.sum(case((DataJob.status.in_(("running", "syncing")), 1), else_=0)),
            0,
        ).label("running_count"),
        func.coalesce(
            func.sum(case((DataJob.status == "failed", 1), else_=0)),
            0,
        ).label("failed_count"),
        func.coalesce(
            func.sum(case((DataJob.status.in_(("queued", "pending")), 1), else_=0)),
            0,
        ).label("queued_count"),
        func.coalesce(
            func.sum(case((DataJob.status == "completed", 1), else_=0)),
            0,
        ).label("completed_count"),
        func.max(case((DataJob.status == "completed", DataJob.finished_at), else_=None)).label(
            "latest_success_at"
        ),
    )
    if conditions:
        summary_statement = summary_statement.where(*conditions)
    summary_row = db.execute(summary_statement).one()._mapping

    return DataJobWorkbenchRead(
        items=project_data_jobs_with_executions(db, items, user_id=user_id),
        total=total,
        summary=DataJobSummaryRead(
            running_count=int(summary_row["running_count"] or 0),
            failed_count=int(summary_row["failed_count"] or 0),
            queued_count=int(summary_row["queued_count"] or 0),
            completed_count=int(summary_row["completed_count"] or 0),
            latest_success_at=cast(datetime | None, summary_row["latest_success_at"]),
        ),
        limit=limit,
        offset=offset,
    )


def build_data_job_workbench_conditions(
    *,
    provider_code: str | None,
    dataset: str | None,
    status_filter: str | None,
    job_type: str | None,
    search: str | None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if provider_code:
        conditions.append(DataJob.provider_code == provider_code)
    if dataset:
        conditions.append(DataJob.dataset == dataset)
    if status_filter:
        conditions.append(DataJob.status == status_filter)
    if job_type:
        conditions.append(DataJob.job_type == job_type)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                DataJob.job_code.ilike(pattern),
                DataJob.dataset.ilike(pattern),
                DataJob.provider_code.ilike(pattern),
                DataJob.error_message.ilike(pattern),
            )
        )
    return conditions
