"""数据资产与来源控制面的目标 HTTP API。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from time import perf_counter
from typing import Annotated, Any, Literal, Never

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.api.dependencies.data_platform import (
    get_cached_standard_data_service,
    get_data_platform_access_service,
    get_data_platform_catalog_service,
    get_data_platform_operations_service,
    get_data_platform_principal,
    get_data_platform_publication_service,
    get_standard_data_application_service,
)
from app.application.data import (
    AssetCatalogFilter,
    AutomationEvaluationError,
    AutomationPolicyFilter,
    AutomationPolicyNotFoundError,
    CancelDataRunRequest,
    CatalogCursorError,
    CatalogNotFoundError,
    CatalogPageRequest,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
    CreateAutomationPolicyRequest,
    CreateManualRunRequest,
    CreateSourceRequest,
    DataAccessConflictError,
    DataAccessNotFoundError,
    DataAccessPermissionDeniedError,
    DataAccessService,
    DataAccessServiceUnavailableError,
    DataAccessValidationError,
    DataCatalogService,
    DataExportInput,
    DataOperationsConcurrencyError,
    DataOperationsError,
    DataOperationsNotFoundError,
    DataOperationsPermissionDeniedError,
    DataOperationsService,
    DataOperationsServiceUnavailableError,
    DataOperationsStateError,
    DataOperationsValidationError,
    DataPublicationBlockedError,
    DataPublicationConcurrencyError,
    DataPublicationNotFoundError,
    DataPublicationPermissionDeniedError,
    DataPublicationService,
    DataPublicationServiceUnavailableError,
    DataPublicationValidationError,
    DataQueryInput,
    DataRunFilter,
    DataScopeInput,
    FitnessContextRequest,
    PublishReleaseCommand,
    QualityIssueDispositionRequest,
    RetryDataRunRequest,
    RunCreationError,
    RunIdempotencyConflictError,
    RunRequestValidationError,
    RunResolutionError,
    SourceCatalogFilter,
    SourceConflictError,
    SourceConnectionTestRequest,
    SourceControlConcurrencyError,
    SourceControlError,
    SourceNotFoundError,
    SourceProbeRejectedError,
    SourceValidationError,
    TaskExecutionConcurrencyError,
    TaskExecutionError,
    TaskExecutionNotFoundError,
    TaskExecutionStateError,
    TriggerAutomationPolicyRequest,
    UpdateAutomationPolicyRequest,
    UpdateSourceRequest,
)
from app.application.data.standard_data import (
    LiveStandardDataRequest,
    StandardDataApplicationService,
    StandardDataReadRequest,
)
from app.application.data.standard_data_cache import CachedStandardDataService
from app.application.data.standard_data_catalog import StandardDataItemNotFoundError
from app.application.data.standard_data_filters import StandardDataFilter
from app.application.data.standard_data_runtime import (
    StandardDataRequestError,
    StandardDataSourceUnavailableError,
)
from app.observability import data_platform_metrics
from app.schemas.data_platform import (
    AcceptedDataRunRead,
    AssetCheckResultPageRead,
    AssetMaterializationPageRead,
    AssetReleaseCreate,
    AssetReleasePageRead,
    AutomationPolicyCreate,
    AutomationPolicyPageRead,
    AutomationPolicyRead,
    AutomationPolicyTrigger,
    AutomationPolicyUpdate,
    CachedStandardDataQueryCreate,
    CachedStandardDataRead,
    DataAssetDetailRead,
    DataAssetPageRead,
    DataContractPageRead,
    DataExportCreate,
    DataExportQueryCreate,
    DataExportRead,
    DataPlatformErrorResponse,
    DataQueryCreate,
    DataQueryRead,
    DataRunCancel,
    DataRunCreate,
    DataRunDetailRead,
    DataRunPageRead,
    DataRunRetry,
    DatasetSnapshotPageRead,
    DatasetSnapshotRead,
    DataSourceCatalogRead,
    DataSourceCreate,
    DataSourcePageRead,
    DataSourceStreamCatalogRead,
    DataSourceUpdate,
    FitnessEvaluationCreate,
    FitnessEvaluationRead,
    LineageGraphRead,
    LiveStandardDataQueryCreate,
    LiveStandardDataRead,
    MaterializationDefinitionPageRead,
    PublishedAssetReleaseRead,
    QualityIssueDisposition,
    QualityIssuePageRead,
    QualityIssueRead,
    SourceConnectionTestCreate,
    SourceConnectionTestRead,
    SourceConnectorApiCatalogRead,
    SourceConnectorRead,
    SourceHealthCheckBatchRead,
    SourceHealthCheckCreate,
    StandardDataCacheDeleteRead,
    StandardDataCacheOverviewRead,
    StandardDataItemPageRead,
    StandardDataItemRead,
)

router = APIRouter(prefix="/data", tags=["data"])
_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    403: {"model": DataPlatformErrorResponse, "description": "权限不足"},
    404: {"model": DataPlatformErrorResponse, "description": "资源不存在"},
    409: {"model": DataPlatformErrorResponse, "description": "状态或并发冲突"},
    422: {"model": DataPlatformErrorResponse, "description": "输入或游标无效"},
    503: {"model": DataPlatformErrorResponse, "description": "运行时能力不可用"},
}


def _execute[T](operation: Callable[[], T]) -> T:
    try:
        return operation()
    except DataAccessPermissionDeniedError as exc:
        _raise_error(status.HTTP_403_FORBIDDEN, "permission_denied", str(exc))
    except DataAccessNotFoundError as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))
    except DataAccessConflictError as exc:
        _raise_error(status.HTTP_409_CONFLICT, "access_conflict", str(exc))
    except CatalogPermissionDeniedError as exc:
        _raise_error(status.HTTP_403_FORBIDDEN, "permission_denied", str(exc))
    except DataOperationsPermissionDeniedError as exc:
        _raise_error(status.HTTP_403_FORBIDDEN, "permission_denied", str(exc))
    except DataPublicationPermissionDeniedError as exc:
        _raise_error(status.HTTP_403_FORBIDDEN, "permission_denied", str(exc))
    except (CatalogNotFoundError, SourceNotFoundError) as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))
    except (
        DataOperationsNotFoundError,
        AutomationPolicyNotFoundError,
        TaskExecutionNotFoundError,
        DataPublicationNotFoundError,
    ) as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "invalid_request", str(exc))
    except (
        SourceControlConcurrencyError,
        SourceConflictError,
        DataOperationsConcurrencyError,
        TaskExecutionConcurrencyError,
        RunIdempotencyConflictError,
        DataPublicationConcurrencyError,
    ) as exc:
        _raise_error(status.HTTP_409_CONFLICT, "release_conflict", str(exc))
    except (DataOperationsStateError, TaskExecutionStateError, RunResolutionError) as exc:
        _raise_error(status.HTTP_409_CONFLICT, "invalid_request", str(exc))
    except DataPublicationBlockedError as exc:
        _raise_error(status.HTTP_409_CONFLICT, "fitness_blocked", str(exc))
    except CatalogCursorError as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_cursor", str(exc))
    except (
        CatalogValidationError,
        DataOperationsValidationError,
        RunRequestValidationError,
        SourceValidationError,
        SourceProbeRejectedError,
        DataPublicationValidationError,
        DataAccessValidationError,
    ) as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_request", str(exc))
    except CatalogServiceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "service_unavailable",
            str(exc),
        )
    except DataOperationsServiceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "source_unavailable",
            str(exc),
        )
    except DataPublicationServiceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "service_unavailable",
            str(exc),
        )
    except DataAccessServiceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "service_unavailable",
            str(exc),
        )
    except AutomationEvaluationError as exc:
        _raise_error(status.HTTP_409_CONFLICT, "invalid_request", str(exc))
    except (RunCreationError, TaskExecutionError, DataOperationsError) as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "internal_error",
            str(exc),
        )
    except StandardDataItemNotFoundError as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))
    except StandardDataRequestError as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_request", str(exc))
    except StandardDataSourceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "source_unavailable",
            str(exc),
            diagnostics=exc.diagnostics,
        )
    except SourceControlError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "source_control_unavailable",
            str(exc),
        )


def _raise_error(
    status_code: int,
    code: str,
    message: str,
    *,
    diagnostics: Mapping[str, object] | None = None,
) -> Never:
    raise HTTPException(
        status_code=status_code,
        detail={
            "code": code,
            "message": message,
            "diagnostics": dict(diagnostics or {}),
        },
    )


def _source_secret_payload(
    payload: DataSourceCreate | DataSourceUpdate | SourceConnectionTestCreate,
) -> dict[str, Any]:
    """仅在应用服务调用边界解包 Token，避免敏感值进入 DTO 的字符串表示。"""

    values = payload.model_dump()
    credentials = values.get("credentials")
    if isinstance(credentials, dict):
        values["credentials"] = {
            key: value.get_secret_value() if hasattr(value, "get_secret_value") else str(value)
            for key, value in credentials.items()
        }
    return values


@router.get(
    "/standard-items",
    response_model=StandardDataItemPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询中低频量化标准数据目录",
)
def list_standard_data_items(
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    service: Annotated[
        StandardDataApplicationService,
        Depends(get_standard_data_application_service),
    ],
    search: Annotated[str | None, Query(max_length=160)] = None,
) -> object:
    items = service.list_items(search=search)
    return {"items": items, "total": len(items)}


@router.get(
    "/standard-items/{item_code}",
    response_model=StandardDataItemRead,
    responses=_ERROR_RESPONSES,
    summary="查询标准数据定义",
)
def get_standard_data_item(
    item_code: str,
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    service: Annotated[
        StandardDataApplicationService,
        Depends(get_standard_data_application_service),
    ],
) -> object:
    return _execute(lambda: service.get_item(item_code))


@router.post(
    "/standard-items/{item_code}/read",
    response_model=CachedStandardDataRead,
    responses=_ERROR_RESPONSES,
    summary="按需读取并缓存标准数据",
    description=(
        "FastAPI 将请求转换为平台内部标准数据调用。内部服务先按数据对象和时间范围检查"
        "数据库缓存；缓存仍在有效期内时直接返回，仅在缺失或过期时调用固定来源 API"
        "并写回标准数据缓存。"
    ),
)
def read_cached_standard_data(
    item_code: str,
    payload: CachedStandardDataQueryCreate,
    service: Annotated[
        StandardDataApplicationService,
        Depends(get_standard_data_application_service),
    ],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.read(
            item_code,
            StandardDataReadRequest(
                object_ids=payload.object_ids,
                start=payload.start,
                end=payload.end,
                refresh=payload.refresh,
                limit=payload.limit,
                filters=tuple(
                    StandardDataFilter(
                        field=condition.field,
                        operator=condition.operator,
                        values=condition.values,
                    )
                    for condition in payload.filters
                ),
            ),
        )
    )


@router.get(
    "/standard-items/{item_code}/cache",
    response_model=StandardDataCacheOverviewRead,
    responses=_ERROR_RESPONSES,
    summary="查看标准数据缓存",
    description="按标准数据项查看缓存对象、覆盖范围、有效期、来源与数据量。",
)
def list_standard_data_cache(
    item_code: str,
    service: Annotated[CachedStandardDataService, Depends(get_cached_standard_data_service)],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    cache_status: Annotated[Literal["all", "fresh", "expired"], Query(alias="status")] = "all",
) -> object:
    return _execute(lambda: service.list_cache(item_code, status=cache_status))


@router.post(
    "/standard-items/{item_code}/cache/{cache_id}/refresh",
    response_model=CachedStandardDataRead,
    responses=_ERROR_RESPONSES,
    summary="重新获取一条标准数据缓存",
    description="使用原缓存的对象和时间范围重新调用外部数据源，并覆盖缓存内容。",
)
def refresh_standard_data_cache(
    item_code: str,
    cache_id: str,
    service: Annotated[CachedStandardDataService, Depends(get_cached_standard_data_service)],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.refresh_cache_entry(item_code, cache_id))


@router.delete(
    "/standard-items/{item_code}/cache/expired",
    response_model=StandardDataCacheDeleteRead,
    responses=_ERROR_RESPONSES,
    summary="清理标准数据的过期缓存",
)
def delete_expired_standard_data_cache(
    item_code: str,
    service: Annotated[CachedStandardDataService, Depends(get_cached_standard_data_service)],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return {"deleted_count": _execute(lambda: service.delete_expired_cache(item_code))}


@router.delete(
    "/standard-items/{item_code}/cache/{cache_id}",
    response_model=StandardDataCacheDeleteRead,
    responses=_ERROR_RESPONSES,
    summary="删除一条标准数据缓存",
)
def delete_standard_data_cache(
    item_code: str,
    cache_id: str,
    service: Annotated[CachedStandardDataService, Depends(get_cached_standard_data_service)],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    deleted = _execute(lambda: service.delete_cache_entry(item_code, cache_id))
    if not deleted:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", "缓存记录不存在。")
    return {"deleted_count": 1}


@router.post(
    "/standard-items/{item_code}/live",
    response_model=LiveStandardDataRead,
    responses=_ERROR_RESPONSES,
    summary="实时获取不落库的标准数据",
    description=(
        "FastAPI 将请求转换为平台内部标准数据调用。内部服务每次直接调用目录固定的"
        "来源包 API，响应不会写入标准数据存储。"
    ),
)
def query_live_standard_data(
    item_code: str,
    payload: LiveStandardDataQueryCreate,
    service: Annotated[
        StandardDataApplicationService,
        Depends(get_standard_data_application_service),
    ],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.live(
            item_code,
            LiveStandardDataRequest(
                limit=payload.limit,
                index_scope=payload.index_scope,
            ),
        )
    )


@router.get(
    "/assets",
    response_model=DataAssetPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询数据资产目录",
)
def list_assets(
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    domain: Annotated[str | None, Query(max_length=96)] = None,
    asset_kind: str | None = None,
    lifecycle_status: str | None = None,
    search: Annotated[str | None, Query(max_length=160)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_assets(
            AssetCatalogFilter(
                domain=domain,
                asset_kind=asset_kind,
                lifecycle_status=lifecycle_status,
                search=search,
            ),
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
        )
    )


@router.get(
    "/assets/{asset_key}",
    response_model=DataAssetDetailRead,
    responses=_ERROR_RESPONSES,
    summary="查询数据资产详情",
)
def get_asset(
    asset_key: str,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.get_asset(asset_key, principal))


@router.get(
    "/assets/{asset_key}/contracts",
    response_model=DataContractPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询数据契约修订",
)
def list_asset_contracts(
    asset_key: str,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    lifecycle_status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_contracts(
            asset_key,
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            lifecycle_status=lifecycle_status,
        )
    )


@router.get(
    "/assets/{asset_key}/materialization-definitions",
    response_model=MaterializationDefinitionPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询资产物化定义",
)
def list_asset_materialization_definitions(
    asset_key: str,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    lifecycle_status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_materialization_definitions(
            asset_key,
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            lifecycle_status=lifecycle_status,
        )
    )


@router.get(
    "/assets/{asset_key}/materializations",
    response_model=AssetMaterializationPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询资产物化历史",
)
def list_asset_materializations(
    asset_key: str,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    status: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_asset_materializations(
            asset_key,
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            status=status,
        )
    )


@router.get(
    "/source-connectors",
    response_model=tuple[SourceConnectorRead, ...],
    responses=_ERROR_RESPONSES,
    summary="查询可用来源连接器",
)
def list_source_connectors(
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.list_source_connectors(principal))


@router.get(
    "/source-connectors/{connector_code}/revisions/{connector_revision}/apis",
    response_model=SourceConnectorApiCatalogRead,
    responses=_ERROR_RESPONSES,
    summary="查询连接器原始 API 目录",
)
def get_source_connector_apis(
    connector_code: str,
    connector_revision: int,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.get_source_connector_apis(
            connector_code,
            connector_revision,
            principal,
        )
    )


@router.get(
    "/sources",
    response_model=DataSourcePageRead,
    responses=_ERROR_RESPONSES,
    summary="查询已配置数据来源",
)
def list_sources(
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    connector_code: Annotated[str | None, Query(max_length=96)] = None,
    environment: str | None = None,
    health_status: str | None = None,
    search: Annotated[str | None, Query(max_length=160)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_sources(
            SourceCatalogFilter(
                connector_code=connector_code,
                environment=environment,
                health_status=health_status,
                search=search,
            ),
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
        )
    )


@router.post(
    "/sources",
    response_model=DataSourceCatalogRead,
    status_code=status.HTTP_201_CREATED,
    responses=_ERROR_RESPONSES,
    summary="创建数据来源",
)
def create_source(
    payload: DataSourceCreate,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.create_source(
            CreateSourceRequest(**_source_secret_payload(payload)),
            principal,
        )
    )


@router.post(
    "/source-connections/test",
    response_model=SourceConnectionTestRead,
    responses=_ERROR_RESPONSES,
    summary="测试未保存的数据来源连接",
)
def test_source_connection(
    payload: SourceConnectionTestCreate,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.test_source_connection(
            SourceConnectionTestRequest(**_source_secret_payload(payload)),
            principal,
        )
    )


@router.get(
    "/sources/{source_id}",
    response_model=DataSourceCatalogRead,
    responses=_ERROR_RESPONSES,
    summary="查询数据来源详情",
)
def get_source(
    source_id: str,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.get_source(source_id, principal))


@router.patch(
    "/sources/{source_id}",
    response_model=DataSourceCatalogRead,
    responses=_ERROR_RESPONSES,
    summary="更新数据来源",
)
def update_source(
    source_id: str,
    payload: DataSourceUpdate,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.update_source(
            source_id,
            UpdateSourceRequest(**_source_secret_payload(payload)),
            principal,
        )
    )


@router.delete(
    "/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_ERROR_RESPONSES,
    summary="删除数据来源并保留历史审计",
)
def delete_source(
    source_id: str,
    expected_lock_version: Annotated[int, Query(ge=1)],
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> None:
    _execute(
        lambda: service.delete_source(
            source_id,
            expected_lock_version,
            principal,
        )
    )


@router.get(
    "/sources/{source_id}/streams",
    response_model=tuple[DataSourceStreamCatalogRead, ...],
    responses=_ERROR_RESPONSES,
    summary="查询来源数据流",
)
def list_source_streams(
    source_id: str,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.list_source_streams(source_id, principal))


@router.post(
    "/sources/{source_id}/health-check",
    response_model=SourceHealthCheckBatchRead,
    responses=_ERROR_RESPONSES,
    summary="执行来源健康检查",
)
def run_source_health_check(
    source_id: str,
    payload: SourceHealthCheckCreate,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.run_source_health_check(
            source_id,
            principal,
            source_stream_id=payload.source_stream_id,
        )
    )


@router.get(
    "/assets/{asset_key}/check-results",
    response_model=AssetCheckResultPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询资产检查结果",
)
def list_asset_check_results(
    asset_key: str,
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    check_status: str | None = None,
    severity: str | None = None,
    run_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_check_results(
            asset_key,
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            status=check_status,
            severity=severity,
            run_id=run_id,
        )
    )


@router.get(
    "/quality-issues",
    response_model=QualityIssuePageRead,
    responses=_ERROR_RESPONSES,
    summary="查询质量异常",
)
def list_data_platform_quality_issues(
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    asset_key: Annotated[str | None, Query(max_length=160)] = None,
    issue_status: str | None = None,
    owner: Annotated[str | None, Query(max_length=160)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_quality_issues(
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            asset_key=asset_key,
            status=issue_status,
            owner=owner,
        )
    )


@router.get(
    "/quality-issues/{issue_id}",
    response_model=QualityIssueRead,
    responses=_ERROR_RESPONSES,
    summary="查询质量异常详情",
)
def get_data_platform_quality_issue(
    issue_id: str,
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.get_quality_issue(issue_id, principal))


@router.post(
    "/quality-issues/{issue_id}/dispositions",
    response_model=QualityIssueRead,
    responses=_ERROR_RESPONSES,
    summary="处置质量异常",
)
def dispose_quality_issue(
    issue_id: str,
    payload: QualityIssueDisposition,
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.dispose_quality_issue(
            issue_id,
            QualityIssueDispositionRequest(**payload.model_dump()),
            principal,
        )
    )


@router.get(
    "/snapshots",
    response_model=DatasetSnapshotPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询 DatasetSnapshot",
)
def list_snapshots(
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    asset_key: Annotated[str | None, Query(max_length=160)] = None,
    degraded: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_snapshots(
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            asset_key=asset_key,
            degraded=degraded,
        )
    )


@router.get(
    "/snapshots/{snapshot_id}",
    response_model=DatasetSnapshotRead,
    responses=_ERROR_RESPONSES,
    summary="查询 DatasetSnapshot 详情",
)
def get_snapshot(
    snapshot_id: str,
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.get_snapshot(snapshot_id, principal))


@router.post(
    "/assets/{asset_key}/fitness-evaluations",
    response_model=FitnessEvaluationRead,
    responses=_ERROR_RESPONSES,
    summary="评估候选 Snapshot 适用性",
)
def evaluate_asset_fitness(
    asset_key: str,
    payload: FitnessEvaluationCreate,
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.evaluate_fitness(
            asset_key,
            _fitness_context(payload),
            principal,
        )
    )


@router.get(
    "/releases",
    response_model=AssetReleasePageRead,
    responses=_ERROR_RESPONSES,
    summary="查询 AssetRelease",
)
def list_releases(
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    asset_key: Annotated[str | None, Query(max_length=160)] = None,
    channel: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_releases(
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
            asset_key=asset_key,
            channel=channel,
        )
    )


@router.post(
    "/snapshots/{snapshot_id}/releases",
    response_model=PublishedAssetReleaseRead,
    status_code=status.HTTP_201_CREATED,
    responses=_ERROR_RESPONSES,
    summary="发布 AssetRelease",
)
def publish_release(
    snapshot_id: str,
    payload: AssetReleaseCreate,
    service: Annotated[
        DataPublicationService,
        Depends(get_data_platform_publication_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.publish_release(
            snapshot_id,
            PublishReleaseCommand(
                release_id=payload.release_id,
                channel=payload.channel,
                expected_generation=payload.expected_generation,
                expected_lock_version=payload.expected_lock_version,
                publication_reason=payload.publication_reason,
                confirmation=payload.confirmation,
                fitness=(None if payload.fitness is None else _fitness_context(payload.fitness)),
                expected_fitness_evaluation_hash=(payload.expected_fitness_evaluation_hash),
                fitness_evaluated_at=payload.fitness_evaluated_at,
            ),
            principal,
        )
    )


@router.post(
    "/query",
    response_model=DataQueryRead,
    responses=_ERROR_RESPONSES,
    summary="执行固定版本的有界数据查询",
    description=(
        "只接受 typed selector、范围、字段和预算；服务端解析不可变 Release/Snapshot，"
        "不接受任意 SQL、对象路径或客户端自报消费者身份。"
    ),
)
def query_data(
    payload: DataQueryCreate,
    service: Annotated[
        DataAccessService,
        Depends(get_data_platform_access_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    started = perf_counter()
    result_label = "error"
    try:
        result = _execute(
            lambda: service.query(
                _data_query_input(payload),
                principal,
            )
        )
        result_label = "success"
        row_count = getattr(result, "row_count", None)
        if isinstance(row_count, int) and not isinstance(row_count, bool):
            data_platform_metrics.snapshot_query_rows.labels(payload.mode).observe(row_count)
        return result
    finally:
        data_platform_metrics.snapshot_query_duration.labels(
            payload.mode,
            result_label,
        ).observe(max(perf_counter() - started, 0))


@router.post(
    "/exports",
    response_model=DataExportRead,
    status_code=status.HTTP_201_CREATED,
    responses=_ERROR_RESPONSES,
    summary="创建绑定 QueryReceipt 的受审数据导出",
    description=(
        "服务端重新执行有界查询并验签回执后提交不可变 Arrow/Parquet；"
        "响应只返回 opaque artifact ref，不公开对象存储 URI 或文件路径。"
    ),
)
def create_data_export(
    payload: DataExportCreate,
    service: Annotated[
        DataAccessService,
        Depends(get_data_platform_access_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.export(
            DataExportInput(
                query=_data_query_input(payload.query),
                format=payload.format,
                reason=payload.reason,
                ttl_seconds=payload.ttl_seconds,
                max_bytes=payload.max_bytes,
            ),
            principal,
        )
    )


@router.get(
    "/lineage",
    response_model=LineageGraphRead,
    responses=_ERROR_RESPONSES,
    summary="查询 Snapshot 的 typed lineage graph",
    description=(
        "从已闭合的 Run/Dataset/QueryReceipt 事实构造有界 nodes/edges；"
        "下游消费者只对 operator/admin 开放。"
    ),
)
def get_data_lineage(
    service: Annotated[
        DataAccessService,
        Depends(get_data_platform_access_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    snapshot_id: Annotated[str, Query(min_length=36, max_length=36)],
    include_consumers: bool = False,
    max_nodes: Annotated[int, Query(ge=1, le=500)] = 200,
) -> object:
    return _execute(
        lambda: service.lineage(
            snapshot_id=snapshot_id,
            include_consumers=include_consumers,
            max_nodes=max_nodes,
            principal=principal,
        )
    )


def _data_query_input(
    payload: DataQueryCreate | DataExportQueryCreate,
) -> DataQueryInput:
    return DataQueryInput(
        asset_key=payload.selector.asset_key,
        release_id=payload.selector.release_id,
        snapshot_id=payload.selector.snapshot_id,
        release_channel=payload.selector.release_channel,
        mode=payload.mode,
        purpose=payload.purpose,
        scope=DataScopeInput(
            start=payload.scope.start,
            end=payload.scope.end,
            partitions=payload.scope.partitions,
            entity_ids=payload.scope.entity_ids,
        ),
        decision_time=payload.decision_time,
        semantics=payload.semantics,
        selected_fields=payload.selected_fields,
        limit=payload.limit,
        max_scan_bytes=payload.max_scan_bytes,
    )


def _fitness_context(payload: FitnessEvaluationCreate) -> FitnessContextRequest:
    return FitnessContextRequest(
        snapshot_id=payload.snapshot_id,
        purpose=payload.purpose,
        scope_start=payload.scope.start,
        scope_end=payload.scope.end,
        partitions=payload.scope.partitions,
        entity_ids=payload.scope.entity_ids,
        decision_time=payload.decision_time,
        requested_semantics=payload.requested_semantics,
    )


@router.post(
    "/assets/{asset_key}/runs",
    response_model=AcceptedDataRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERROR_RESPONSES,
    summary="创建手工数据运行",
)
def create_data_run(
    asset_key: str,
    payload: DataRunCreate,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=256),
    ],
) -> object:
    return _execute(
        lambda: service.create_manual_run(
            asset_key,
            CreateManualRunRequest(
                selection_mode=payload.selection_mode,
                run_target=payload.run_target,
                scope_start=payload.scope.start,
                scope_end=payload.scope.end,
                partitions=payload.scope.partitions,
                entity_ids=payload.scope.entity_ids,
                source_id=payload.source_id,
                frozen_input_refs=payload.frozen_input_refs,
                release_channel=payload.release_channel,
                execution_budget=payload.execution_budget,
                reason=payload.reason,
            ),
            principal,
            idempotency_key=idempotency_key,
        )
    )


@router.get(
    "/automations",
    response_model=AutomationPolicyPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询自动化政策",
)
def list_automation_policies(
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    asset_key: Annotated[str | None, Query(max_length=160)] = None,
    lifecycle_status: str | None = None,
    trigger_type: str | None = None,
    search: Annotated[str | None, Query(max_length=160)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_automations(
            AutomationPolicyFilter(
                asset_key=asset_key,
                status=lifecycle_status,
                trigger_type=trigger_type,
                search=search,
            ),
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
        )
    )


@router.post(
    "/automations",
    response_model=AutomationPolicyRead,
    status_code=status.HTTP_201_CREATED,
    responses=_ERROR_RESPONSES,
    summary="创建自动化政策修订",
)
def create_automation_policy(
    payload: AutomationPolicyCreate,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.create_automation(
            CreateAutomationPolicyRequest(**payload.model_dump()),
            principal,
        )
    )


@router.get(
    "/automations/{policy_key}",
    response_model=AutomationPolicyRead,
    responses=_ERROR_RESPONSES,
    summary="查询自动化政策详情",
)
def get_automation_policy(
    policy_key: str,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.get_automation(policy_key, principal))


@router.patch(
    "/automations/{policy_key}",
    response_model=AutomationPolicyRead,
    responses=_ERROR_RESPONSES,
    summary="修改自动化政策",
)
def update_automation_policy(
    policy_key: str,
    payload: AutomationPolicyUpdate,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    values = payload.model_dump()
    values["release_channel_set"] = "release_channel" in payload.model_fields_set
    return _execute(
        lambda: service.update_automation(
            policy_key,
            UpdateAutomationPolicyRequest(**values),
            principal,
        )
    )


@router.post(
    "/automations/{policy_key}/runs",
    response_model=AcceptedDataRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERROR_RESPONSES,
    summary="按自动化政策立即创建运行",
)
def trigger_automation_policy(
    policy_key: str,
    payload: AutomationPolicyTrigger,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=256),
    ],
) -> object:
    return _execute(
        lambda: service.trigger_automation(
            policy_key,
            TriggerAutomationPolicyRequest(reason=payload.reason),
            principal,
            idempotency_key=idempotency_key,
        )
    )


@router.get(
    "/runs",
    response_model=DataRunPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询数据运行",
)
def list_data_runs(
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    asset_key: Annotated[str | None, Query(max_length=160)] = None,
    run_status: str | None = None,
    trigger_origin: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> object:
    return _execute(
        lambda: service.list_runs(
            DataRunFilter(
                asset_key=asset_key,
                status=run_status,
                trigger_origin=trigger_origin,
            ),
            CatalogPageRequest(limit=limit, cursor=cursor),
            principal,
        )
    )


@router.get(
    "/runs/{run_id}",
    response_model=DataRunDetailRead,
    responses=_ERROR_RESPONSES,
    summary="查询数据运行详情",
)
def get_data_run(
    run_id: str,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(lambda: service.get_run(run_id, principal))


@router.post(
    "/runs/{run_id}/cancel",
    response_model=DataRunDetailRead,
    responses=_ERROR_RESPONSES,
    summary="取消数据运行",
)
def cancel_data_run(
    run_id: str,
    payload: DataRunCancel,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.cancel_run(
            run_id,
            CancelDataRunRequest(reason=payload.reason),
            principal,
        )
    )


@router.post(
    "/runs/{run_id}/retry",
    response_model=AcceptedDataRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERROR_RESPONSES,
    summary="重跑数据运行",
)
def retry_data_run(
    run_id: str,
    payload: DataRunRetry,
    service: Annotated[
        DataOperationsService,
        Depends(get_data_platform_operations_service),
    ],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=256),
    ],
) -> object:
    return _execute(
        lambda: service.retry_run(
            run_id,
            RetryDataRunRequest(reason=payload.reason),
            principal,
            idempotency_key=idempotency_key,
        )
    )
