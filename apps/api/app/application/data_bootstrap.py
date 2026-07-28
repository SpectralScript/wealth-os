from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_jobs import (
    provider_has_saved_tushare_token,
    resolve_execute_now_providers,
    run_data_job_use_case,
)
from app.core.time import now_china
from app.datahub.jobs.ashare_datasets import AshareDatasetFetcher
from app.datahub.jobs.daily_bars import DailyBarFetcher
from app.models import DataJob, DataProviderHealth, DataProviderRecord
from app.schemas.datahub import (
    AshareBootstrapRunRead,
    AshareBootstrapRunRequest,
    AshareBootstrapStatusRead,
    AshareBootstrapStepRead,
    DataJobRunRequest,
    DataProviderHealthRead,
)

BOOTSTRAP_STEPS = [
    ("provider_check", "Provider 检查", None),
    ("cn_a_instruments", "A 股证券主数据", "cn_a_instruments"),
    ("cn_a_trade_calendar", "A 股交易日历", "cn_a_trade_calendar"),
    ("cn_a_trading_statuses", "A 股停复牌状态", "cn_a_trading_statuses"),
    ("cn_a_daily_bars", "A 股日 K", "cn_a_daily_bars"),
    ("cn_a_adj_factors", "A 股复权因子", "cn_a_adj_factors"),
    ("cn_a_corporate_actions", "A 股公司行动", "cn_a_corporate_actions"),
    ("cn_a_finance_basic", "A 股基础财务", "cn_a_finance_basic"),
]


@dataclass(frozen=True)
class TushareRuntimeConfig:
    token_configured: bool
    base_url: str


ProviderDefaultConfig = Callable[[str], dict[str, object]]
ProviderConfigMerger = Callable[
    [str, dict[str, object] | None, dict[str, object]],
    dict[str, object],
]


def query_ashare_bootstrap_status(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
) -> AshareBootstrapStatusRead:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    resolved_runtime_config = resolve_tushare_runtime_config(runtime_config, provider)
    health = db.scalar(
        select(DataProviderHealth).where(DataProviderHealth.provider_code == "tushare")
    )
    latest_jobs = load_latest_bootstrap_jobs(db)
    return build_ashare_bootstrap_status(
        runtime_config=resolved_runtime_config,
        provider=provider,
        health=health,
        latest_jobs=latest_jobs,
    )


def run_ashare_bootstrap_use_case(
    db: Session,
    *,
    payload: AshareBootstrapRunRequest,
    user_id: str,
    runtime_config: TushareRuntimeConfig,
    daily_bar_provider: DailyBarFetcher,
    ashare_dataset_provider: AshareDatasetFetcher,
    default_config: ProviderDefaultConfig,
    merge_config: ProviderConfigMerger,
) -> AshareBootstrapRunRead:
    provider = ensure_tushare_provider_record(
        db,
        default_config=default_config,
        merge_config=merge_config,
    )
    resolved_runtime_config = resolve_tushare_runtime_config(runtime_config, provider)
    health = upsert_tushare_health(db, runtime_config=resolved_runtime_config)
    provider_step = AshareBootstrapStepRead(
        step_code="provider_check",
        label="Provider 检查",
        dataset=None,
        status="completed" if resolved_runtime_config.token_configured else "blocked",
        message=health.message,
    )
    if not resolved_runtime_config.token_configured:
        db.commit()
        return AshareBootstrapRunRead(
            provider_code=provider.code,
            tushare_token_configured=False,
            provider_health=DataProviderHealthRead.model_validate(health),
            steps=[provider_step, *build_pending_bootstrap_steps()],
        )

    daily_bar_provider, ashare_dataset_provider = resolve_execute_now_providers(
        provider,
        daily_bar_provider=daily_bar_provider,
        ashare_dataset_provider=ashare_dataset_provider,
    )
    steps: list[AshareBootstrapStepRead] = [provider_step]
    for run_payload in build_bootstrap_job_payloads(payload):
        result = run_data_job_use_case(
            db,
            payload=run_payload,
            user_id=user_id,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
        steps.append(
            AshareBootstrapStepRead(
                step_code=run_payload.dataset,
                label=label_for_bootstrap_step(run_payload.dataset),
                dataset=run_payload.dataset,
                status=result.status,
                job_id=result.id,
                records_fetched=result.records_fetched,
                records_inserted=result.records_inserted,
                records_updated=result.records_updated,
                message=(
                    "已进入统一数据产品 Pipeline 队列，后台将完成 Raw、标准化、"
                    "质量门与 Snapshot 发布。"
                    if result.status == "queued"
                    else None
                ),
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


def ensure_tushare_provider_record(
    db: Session,
    *,
    default_config: ProviderDefaultConfig,
    merge_config: ProviderConfigMerger,
) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == "tushare"))
    if provider is None:
        provider = DataProviderRecord(
            code="tushare",
            name="TuShare Pro",
            provider_type="primary",
            config=default_config("tushare"),
            is_active=True,
        )
        db.add(provider)
        db.flush()
        return provider

    provider.name = "TuShare Pro"
    provider.provider_type = provider.provider_type or "primary"
    provider.config = merge_config("tushare", provider.config, {})
    provider.is_active = True
    db.flush()
    return provider


def upsert_tushare_health(
    db: Session,
    *,
    runtime_config: TushareRuntimeConfig,
) -> DataProviderHealth:
    now = now_china()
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


def resolve_tushare_runtime_config(
    runtime_config: TushareRuntimeConfig,
    provider: DataProviderRecord | None,
) -> TushareRuntimeConfig:
    if provider is None or not provider_has_saved_tushare_token(provider):
        return runtime_config
    base_url = (provider.config or {}).get("base_url")
    configured_base_url = runtime_config.base_url
    if isinstance(base_url, str) and base_url.strip():
        configured_base_url = base_url.strip()
    return TushareRuntimeConfig(
        token_configured=True,
        base_url=configured_base_url,
    )


def load_latest_bootstrap_jobs(db: Session) -> dict[str, DataJob]:
    latest_jobs: dict[str, DataJob] = {}
    for _step_code, _label, dataset in BOOTSTRAP_STEPS:
        if dataset is None:
            continue
        job = db.scalar(
            select(DataJob)
            .where(DataJob.provider_code == "tushare", DataJob.dataset == dataset)
            .order_by(DataJob.created_at.desc())
            .limit(1)
        )
        if job is not None:
            latest_jobs[dataset] = job
    return latest_jobs


def build_ashare_bootstrap_status(
    *,
    runtime_config: TushareRuntimeConfig,
    provider: DataProviderRecord | None,
    health: DataProviderHealth | None,
    latest_jobs: dict[str, DataJob],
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
            provider=provider,
            runtime_config=runtime_config,
            health=health,
            latest_jobs=latest_jobs,
        ),
    )


def build_bootstrap_status_steps(
    *,
    provider: DataProviderRecord | None,
    runtime_config: TushareRuntimeConfig,
    health: DataProviderHealth | None,
    latest_jobs: dict[str, DataJob],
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
        steps.append(
            step_from_latest_job(
                step_code=step_code,
                label=label,
                job=latest_jobs.get(dataset),
            )
        )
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
    trading_status_start = max(payload.start, payload.end - timedelta(days=6))
    trading_status_date_params: dict[str, object] = {
        "start": trading_status_start.isoformat(),
        "end": payload.end.isoformat(),
    }
    datasets = [
        ("cn_a_instruments", [], {}),
        ("cn_a_trade_calendar", [], date_params),
        ("cn_a_trading_statuses", [], trading_status_date_params),
        ("cn_a_daily_bars", symbols, date_params),
        ("cn_a_adj_factors", symbols, date_params),
        ("cn_a_corporate_actions", symbols, {}),
        ("cn_a_finance_basic", symbols, {}),
    ]
    return [
        DataJobRunRequest(
            job_code=f"bootstrap_{dataset}_sync",
            provider_code="tushare",
            dataset=dataset,
            market="CN_A",
            symbols=dataset_symbols,
            job_type="bootstrap_sync",
            execute_now=True,
            params=params,
        )
        for dataset, dataset_symbols, params in datasets
    ]


def label_for_bootstrap_step(dataset: str) -> str:
    for step_code, label, _dataset in BOOTSTRAP_STEPS:
        if step_code == dataset:
            return label
    return dataset
