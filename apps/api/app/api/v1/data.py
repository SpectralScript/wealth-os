from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.data_bootstrap import (
    TushareRuntimeConfig,
    query_ashare_bootstrap_status,
    run_ashare_bootstrap_use_case,
)
from app.application.data_imports import (
    EtfHoldingImportError,
    EtfHoldingSnapshotInstrumentNotFoundError,
    GicsClassificationImportError,
    import_etf_holding_snapshot_use_case,
    import_gics_classifications_use_case,
    query_etf_holding_snapshots,
    query_gics_imports,
)
from app.application.data_jobs import (
    DataJobCommandError,
    query_data_job_workbench,
    query_data_jobs,
    run_data_job_use_case,
)
from app.application.data_overview import (
    query_data_dimensions,
    query_data_overview,
)
from app.application.data_providers import (
    DataProviderNotFoundError,
    check_all_data_provider_health,
    check_data_provider_health,
    provider_operational_state,
    query_data_providers,
    save_data_provider_config,
)
from app.application.data_providers import (
    build_provider_config as build_catalog_provider_config,
)
from app.application.data_providers import (
    default_config_from_catalog as build_default_provider_config,
)
from app.application.data_records import (
    DataQualityIssueNotFoundError,
    InvalidDataItemKeyFilterError,
    query_data_item_records,
    query_lineage_events,
    query_quality_issues,
    resolve_quality_issue_by_id,
)
from app.application.data_sources import (
    UnsupportedDataSourceSelectionError,
    save_dimension_source_selections,
)
from app.application.data_workspace import query_data_workspace_overview
from app.core.config import get_settings
from app.datahub.catalog.control_plane import (
    DATA_DIMENSION_BY_CODE,
    DATASET_CATALOG,
    DATASET_CATALOG_BY_CODE,
    PROVIDER_CATALOG,
    PROVIDER_CATALOG_BY_CODE,
    SUPPORTED_PROVIDER_CODES,
)
from app.datahub.jobs.ashare_datasets import (
    AshareDatasetFetcher,
)
from app.datahub.jobs.daily_bars import (
    DailyBarFetcher,
)
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.registry import (
    run_provider_health_check,
)
from app.db.session import get_db
from app.models import (
    User,
)
from app.schemas.datahub import (
    AshareBootstrapRunRead,
    AshareBootstrapRunRequest,
    AshareBootstrapStatusRead,
    DataDimensionCatalogRead,
    DataDimensionSourceSelectionUpdate,
    DataItemRecordListRead,
    DataJobRead,
    DataJobRunRequest,
    DataJobWorkbenchRead,
    DataLineageEventRead,
    DataOverviewRead,
    DataProviderCatalogRead,
    DataProviderConfigUpdate,
    DataProviderHealthRead,
    DataProviderWithHealthRead,
    DataQualityIssueRead,
    DataSourceSelectionBulkRead,
    DataWorkspaceOverviewRead,
    EtfHoldingSnapshotImportRequest,
    EtfHoldingSnapshotRead,
    GicsClassificationImportRead,
    GicsClassificationImportRequest,
)

__all__ = ["provider_operational_state"]

router = APIRouter(prefix="/data", tags=["data"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=500)]
Offset = Annotated[int, Query(ge=0)]
WorkbenchLimit = Annotated[int, Query(ge=1, le=100)]


def data_job_http_status(error: DataJobCommandError) -> int:
    return {
        "provider_not_found": status.HTTP_404_NOT_FOUND,
        "invalid_payload": status.HTTP_422_UNPROCESSABLE_CONTENT,
        "result_not_found": status.HTTP_500_INTERNAL_SERVER_ERROR,
    }.get(error.error_code, status.HTTP_400_BAD_REQUEST)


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



def default_config_from_catalog(code: str) -> dict[str, object]:
    return build_default_provider_config(code, catalog_by_code=PROVIDER_CATALOG_BY_CODE)


@router.get(
    "/provider-catalog",
    response_model=DataProviderCatalogRead,
    summary="查看可配置数据源目录",
    description="返回系统内置的数据源候选、配置字段和内部同步数据目录。",
)
def get_provider_catalog(current_user: CurrentUser) -> DataProviderCatalogRead:
    return DataProviderCatalogRead(providers=PROVIDER_CATALOG, datasets=DATASET_CATALOG)


@router.get(
    "/etf-holdings/snapshots",
    response_model=list[EtfHoldingSnapshotRead],
    summary="查看 ETF 正式持仓与申赎篮子导入记录",
    description="返回来源证据、质量覆盖和穿透准入结论，不返回原始披露文件。",
)
def get_etf_holding_snapshots(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[EtfHoldingSnapshotRead]:
    try:
        return query_etf_holding_snapshots(db, limit=limit)
    except EtfHoldingSnapshotInstrumentNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ETF 持仓快照引用的证券主数据不存在。",
        ) from error


@router.post(
    "/etf-holdings/snapshots",
    response_model=EtfHoldingSnapshotRead,
    status_code=status.HTTP_201_CREATED,
    summary="导入 ETF 正式披露持仓或 PCF",
    description=(
        "整批校验证券身份、披露时间、权重、数量和来源记录；实际组合与 PCF "
        "使用不同口径，PCF 永远不会冒充实际持仓进入风险穿透。"
    ),
)
def post_etf_holding_snapshot(
    payload: EtfHoldingSnapshotImportRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> EtfHoldingSnapshotRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅管理员或交易员可以导入 ETF 正式披露文件。",
        )
    try:
        return import_etf_holding_snapshot_use_case(
            db,
            imported_by_user_id=current_user.id,
            payload=payload,
        )
    except EtfHoldingImportError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    except EtfHoldingSnapshotInstrumentNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="ETF 持仓快照引用的证券主数据不存在。",
        ) from error


@router.get(
    "/gics/imports",
    response_model=list[GicsClassificationImportRead],
    summary="查看 GICS 授权文件导入记录",
    description="仅返回批次摘要、来源证据和质量发现，不返回原始授权文件内容。",
)
def get_gics_imports(
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[GicsClassificationImportRead]:
    return query_gics_imports(db, limit=limit)


@router.post(
    "/gics/imports",
    response_model=GicsClassificationImportRead,
    status_code=status.HTTP_201_CREATED,
    summary="导入 GICS 正式授权分类文件",
    description=(
        "校验授权参考、永久证券标识、四级代码和有效区间；任一行失败时整批拒绝，"
        "且原始 CSV 不会持久化。"
    ),
)
def post_gics_import(
    payload: GicsClassificationImportRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> GicsClassificationImportRead:
    if {role.code for role in current_user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅管理员或交易员可以导入 GICS 授权分类文件。",
        )
    try:
        return import_gics_classifications_use_case(
            db,
            imported_by_user_id=current_user.id,
            payload=payload,
        )
    except GicsClassificationImportError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error


@router.get(
    "/overview",
    response_model=DataOverviewRead,
    summary="查看 DataHub 控制面概览",
    description="按两级数据维度聚合数据源选择、最近任务、质量问题和当前状态。",
)
def get_data_overview(current_user: CurrentUser, db: DbSession) -> DataOverviewRead:
    return query_data_overview(db)


@router.get(
    "/workspace-overview",
    response_model=DataWorkspaceOverviewRead,
    summary="查看 DataHub 工作区投影",
    description="按数据项、数据源或运行记录工作区返回有界首屏 read model。",
)
def get_data_workspace_overview(
    current_user: CurrentUser,
    db: DbSession,
    runtime_config: Annotated[TushareRuntimeConfig, Depends(get_tushare_runtime_config)],
    workspace: Literal["items", "sources", "runs"] = "items",
) -> DataWorkspaceOverviewRead:
    return query_data_workspace_overview(
        db,
        workspace=workspace,
        user_id=current_user.id,
        runtime_config=runtime_config,
    )


@router.get(
    "/dimensions",
    response_model=DataDimensionCatalogRead,
    summary="查看内部数据维度目录",
    description="返回中低频量化可能用到的两级数据维度和可选数据源状态。",
)
def get_data_dimensions(
    current_user: CurrentUser,
    db: DbSession,
    q: str | None = None,
    category: str | None = None,
    status_filter: str | None = None,
    importance: str | None = None,
    quality_status: str | None = None,
    issue_type: str | None = None,
) -> DataDimensionCatalogRead:
    return query_data_dimensions(
        db,
        q=q,
        category=category,
        status_filter=status_filter,
        importance=importance,
        quality_status=quality_status,
        issue_type=issue_type,
    )


@router.put(
    "/dimensions/{dimension_code}/source-selections",
    response_model=DataSourceSelectionBulkRead,
    summary="保存数据维度的数据源选择",
    description="按二级数据维度保存数据源优先级，内部映射到该维度需要的同步数据。",
)
def put_dimension_source_selections(
    dimension_code: str,
    payload: DataDimensionSourceSelectionUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> DataSourceSelectionBulkRead:
    dimension = DATA_DIMENSION_BY_CODE.get(dimension_code)
    if dimension is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到数据维度。")

    supported_provider_codes = {mapping.provider_code for mapping in dimension.provider_mappings}
    try:
        return save_dimension_source_selections(
            db,
            dataset_codes=dimension.dataset_codes,
            dimension_market=dimension.market,
            requested_provider_codes=payload.provider_codes,
            supported_provider_codes=supported_provider_codes,
            dataset_catalog_by_code=DATASET_CATALOG_BY_CODE,
            provider_catalog_by_code=PROVIDER_CATALOG_BY_CODE,
        )
    except UnsupportedDataSourceSelectionError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="所选数据源不支持该数据维度。",
        ) from error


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
    return query_data_providers(
        db,
        supported_provider_codes=SUPPORTED_PROVIDER_CODES,
        catalog_by_code=PROVIDER_CATALOG_BY_CODE,
        enabled=enabled,
    )


@router.put(
    "/providers/{code}/config",
    response_model=DataProviderWithHealthRead,
    summary="保存数据源字段配置",
    description="创建或更新数据源注册信息、启用状态和连接字段配置。",
)
def put_provider_config(
    code: str,
    payload: DataProviderConfigUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProviderWithHealthRead:
    try:
        return save_data_provider_config(
            db,
            code=code,
            payload=payload,
            catalog_by_code=PROVIDER_CATALOG_BY_CODE,
            health_checker=run_provider_health_check,
        )
    except DataProviderNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到数据源。",
        ) from error


def build_provider_config(
    code: str,
    current_config: dict[str, object] | None,
    payload_config: dict[str, object],
) -> dict[str, object]:
    return build_catalog_provider_config(
        code,
        current_config,
        payload_config,
        catalog_by_code=PROVIDER_CATALOG_BY_CODE,
    )


@router.post(
    "/providers/health-checks",
    response_model=list[DataProviderHealthRead],
    summary="批量执行数据源健康检查",
    description="按数据源目录注册缺失 provider，并依次执行轻量健康检查。",
)
def post_all_provider_health_checks(
    current_user: CurrentUser,
    db: DbSession,
) -> list[DataProviderHealthRead]:
    return check_all_data_provider_health(
        db,
        provider_catalog=PROVIDER_CATALOG,
        catalog_by_code=PROVIDER_CATALOG_BY_CODE,
        health_checker=run_provider_health_check,
    )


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
    try:
        return check_data_provider_health(
            db,
            code=code,
            catalog_by_code=PROVIDER_CATALOG_BY_CODE,
            health_checker=run_provider_health_check,
        )
    except DataProviderNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到数据源。",
        ) from error


@router.get(
    "/jobs",
    response_model=list[DataJobRead],
    summary="列出数据任务",
    description="返回 DataHub 任务，可按状态、同步数据和数据源筛选。",
)
def list_data_jobs(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    limit: Limit = 100,
) -> list[DataJobRead]:
    return query_data_jobs(
        db,
        user_id=current_user.id,
        provider_code=provider_code,
        dataset=dataset,
        status_filter=status_filter,
        limit=limit,
    )


@router.get(
    "/jobs/workbench",
    response_model=DataJobWorkbenchRead,
    summary="查看数据任务运行工作台",
    description="返回可分页任务、过滤后总数和当前过滤范围内的运行摘要。",
)
def list_data_job_workbench(
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    dataset: str | None = None,
    status_filter: str | None = None,
    job_type: str | None = None,
    search: str | None = None,
    limit: WorkbenchLimit = 50,
    offset: Offset = 0,
) -> DataJobWorkbenchRead:
    return query_data_job_workbench(
        db,
        user_id=current_user.id,
        provider_code=provider_code,
        dataset=dataset,
        status_filter=status_filter,
        job_type=job_type,
        search=search,
        limit=limit,
        offset=offset,
    )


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
    return query_ashare_bootstrap_status(
        db,
        runtime_config=runtime_config,
    )


@router.post(
    "/bootstrap/ashare/run",
    response_model=AshareBootstrapRunRead,
    summary="一键执行 A 股启动数据引导",
    description=(
        "按 provider 检查、证券主数据、交易日历、停复牌状态、日 K、"
        "复权因子、公司行动和基础财务顺序执行同步。"
    ),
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
    try:
        return run_ashare_bootstrap_use_case(
            db,
            payload=payload,
            user_id=current_user.id,
            runtime_config=runtime_config,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
            default_config=default_config_from_catalog,
            merge_config=build_provider_config,
        )
    except DataJobCommandError as error:
        raise HTTPException(
            status_code=data_job_http_status(error),
            detail=error.detail,
        ) from error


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
    try:
        return run_data_job_use_case(
            db,
            payload=payload,
            user_id=current_user.id,
            daily_bar_provider=daily_bar_provider,
            ashare_dataset_provider=ashare_dataset_provider,
        )
    except DataJobCommandError as error:
        raise HTTPException(
            status_code=data_job_http_status(error),
            detail=error.detail,
        ) from error


@router.get(
    "/quality/issues",
    response_model=list[DataQualityIssueRead],
    summary="列出数据质量问题",
    description="返回 DataHub 质量问题，可按状态、严重级别、同步数据和证券筛选。",
)
def list_quality_issues(
    current_user: CurrentUser,
    db: DbSession,
    status_filter: str | None = None,
    severity: str | None = None,
    dataset: str | None = None,
    symbol: str | None = None,
    limit: Limit = 100,
) -> list[DataQualityIssueRead]:
    return query_quality_issues(
        db,
        status_filter=status_filter,
        severity=severity,
        dataset=dataset,
        symbol=symbol,
        limit=limit,
    )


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
    try:
        return resolve_quality_issue_by_id(
            db,
            issue_id=issue_id,
            resolved_by=current_user.id,
        )
    except DataQualityIssueNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到数据质量问题。",
        ) from exc

@router.get(
    "/items/{data_item_code}/records",
    response_model=DataItemRecordListRead,
    summary="查询通用数据项记录",
    description=(
        "查询通用数据项的不可变标准化版本，返回生效、市场已知和系统入库时间，"
        "支持按数据源和通用 key 过滤。"
    ),
)
def list_data_item_records(
    data_item_code: str,
    current_user: CurrentUser,
    db: DbSession,
    provider_code: str | None = None,
    key: Annotated[list[str] | None, Query()] = None,
    limit: Limit = 100,
    offset: Offset = 0,
) -> DataItemRecordListRead:
    try:
        return query_data_item_records(
            db,
            data_item_code=data_item_code,
            provider_code=provider_code,
            raw_key_filters=key or [],
            limit=limit,
            offset=offset,
        )
    except InvalidDataItemKeyFilterError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/lineage",
    response_model=list[DataLineageEventRead],
    summary="列出数据血缘事件",
    description="返回 DataHub 数据血缘记录，可按同步数据、数据源和目标表筛选。",
)
def list_lineage_events(
    current_user: CurrentUser,
    db: DbSession,
    dataset: str | None = None,
    source_provider: str | None = None,
    target_table: str | None = None,
    limit: Limit = 100,
) -> list[DataLineageEventRead]:
    return query_lineage_events(
        db,
        dataset=dataset,
        source_provider=source_provider,
        target_table=target_table,
        limit=limit,
    )
