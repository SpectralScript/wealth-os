from typing import Literal

from sqlalchemy.orm import Session

from app.application.data_bootstrap import TushareRuntimeConfig, query_ashare_bootstrap_status
from app.application.data_jobs import query_data_jobs
from app.application.data_overview import query_data_overview
from app.application.data_providers import query_data_providers
from app.application.data_records import query_quality_issues
from app.core.time import now_china
from app.datahub.catalog.control_plane import (
    DATASET_CATALOG,
    PROVIDER_CATALOG,
    PROVIDER_CATALOG_BY_CODE,
    SUPPORTED_PROVIDER_CODES,
)
from app.schemas.datahub import (
    AshareBootstrapStatusRead,
    DataJobRead,
    DataProviderCatalogRead,
    DataWorkspaceOverviewRead,
)

DataWorkspace = Literal["items", "sources", "runs"]


def query_data_workspace_overview(
    db: Session,
    *,
    workspace: DataWorkspace,
    user_id: str,
    runtime_config: TushareRuntimeConfig,
) -> DataWorkspaceOverviewRead:
    overview = query_data_overview(db) if workspace == "items" else None
    providers = (
        query_data_providers(
            db,
            supported_provider_codes=SUPPORTED_PROVIDER_CODES,
            catalog_by_code=PROVIDER_CATALOG_BY_CODE,
            enabled=None,
        )
        if workspace in {"items", "sources"}
        else []
    )
    jobs = (
        query_data_jobs(
            db,
            user_id=user_id,
            provider_code=None,
            dataset=None,
            status_filter=None,
            limit=20,
        )
        if workspace == "runs"
        else []
    )
    quality_issues = (
        query_quality_issues(
            db,
            status_filter="OPEN",
            severity=None,
            dataset=None,
            symbol=None,
            limit=20,
        )
        if workspace == "items"
        else []
    )
    bootstrap = (
        query_ashare_bootstrap_status(db, runtime_config=runtime_config)
        if workspace == "items"
        else None
    )
    provider_catalog = (
        DataProviderCatalogRead(providers=PROVIDER_CATALOG, datasets=DATASET_CATALOG)
        if workspace in {"items", "sources"}
        else None
    )
    return DataWorkspaceOverviewRead(
        cache_key=f"data-workspace:v1:{workspace}",
        as_of=now_china(),
        workspace=workspace,
        findings=build_data_workspace_findings(
            workspace=workspace,
            jobs=jobs,
            quality_issue_count=len(quality_issues),
            bootstrap=bootstrap,
        ),
        overview=overview,
        providers=providers,
        jobs=jobs,
        quality_issues=quality_issues,
        bootstrap=bootstrap,
        provider_catalog=provider_catalog,
    )


def build_data_workspace_findings(
    *,
    workspace: DataWorkspace,
    jobs: list[DataJobRead],
    quality_issue_count: int,
    bootstrap: AshareBootstrapStatusRead | None,
) -> list[str]:
    findings: list[str] = []
    if workspace == "items" and quality_issue_count:
        findings.append(f"当前有 {quality_issue_count} 个待处理数据质量问题。")
    if workspace == "items" and bootstrap and not bootstrap.tushare_token_configured:
        findings.append("TuShare Token 尚未配置，A 股初始化处于阻断状态。")
    failed_job_count = sum(1 for job in jobs if job.status == "failed")
    if workspace == "runs" and failed_job_count:
        findings.append(f"最近任务中有 {failed_job_count} 个执行失败，请检查错误后重试。")
    return findings
