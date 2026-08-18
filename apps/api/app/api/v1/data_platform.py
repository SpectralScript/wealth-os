"""数据资产与来源控制面的目标 HTTP API。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated, Any, Never

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies.data_platform import (
    get_data_platform_catalog_service,
    get_data_platform_principal,
    get_live_standard_data_service,
    get_standard_data_catalog,
)
from app.application.data import (
    AssetCatalogFilter,
    CatalogCursorError,
    CatalogNotFoundError,
    CatalogPageRequest,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
    ConfigureSourceRequest,
    DataCatalogService,
    SetSourceEnabledRequest,
    SourceCatalogFilter,
    SourceConflictError,
    SourceConnectionTestRequest,
    SourceControlConcurrencyError,
    SourceControlError,
    SourceNotFoundError,
    SourceProbeRejectedError,
    SourceValidationError,
)
from app.application.data.standard_data_catalog import (
    StandardDataCatalog,
    StandardDataItemNotFoundError,
)
from app.application.data.standard_data_runtime import (
    LiveStandardDataService,
    StandardDataRequestError,
    StandardDataSourceUnavailableError,
)
from app.schemas.data_platform import (
    AssetMaterializationPageRead,
    DataAssetDetailRead,
    DataAssetPageRead,
    DataContractPageRead,
    DataPlatformErrorResponse,
    DataSourceCatalogRead,
    DataSourceConfiguration,
    DataSourceEnabledUpdate,
    DataSourcePageRead,
    DataSourceStreamCatalogRead,
    LiveStandardDataQueryCreate,
    LiveStandardDataRead,
    MaterializationDefinitionPageRead,
    SourceConnectionTestCreate,
    SourceConnectionTestRead,
    SourceConnectorApiCatalogRead,
    SourceConnectorRead,
    SourceHealthCheckBatchRead,
    SourceHealthCheckCreate,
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
    except CatalogPermissionDeniedError as exc:
        _raise_error(status.HTTP_403_FORBIDDEN, "permission_denied", str(exc))
    except (CatalogNotFoundError, SourceNotFoundError) as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))
    except (SourceControlConcurrencyError, SourceConflictError) as exc:
        _raise_error(status.HTTP_409_CONFLICT, "release_conflict", str(exc))
    except CatalogCursorError as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_cursor", str(exc))
    except (
        CatalogValidationError,
        SourceValidationError,
        SourceProbeRejectedError,
    ) as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_request", str(exc))
    except CatalogServiceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "service_unavailable",
            str(exc),
        )
    except StandardDataItemNotFoundError as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))
    except StandardDataRequestError as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_request", str(exc))
    except StandardDataSourceUnavailableError as exc:
        source_disabled = exc.diagnostics.get("stage") == "source_disabled"
        _raise_error(
            status.HTTP_409_CONFLICT if source_disabled else status.HTTP_503_SERVICE_UNAVAILABLE,
            "source_disabled" if source_disabled else "source_unavailable",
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
    payload: DataSourceConfiguration | SourceConnectionTestCreate,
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
    catalog: Annotated[StandardDataCatalog, Depends(get_standard_data_catalog)],
    search: Annotated[str | None, Query(max_length=160)] = None,
) -> object:
    items = catalog.list_items(search=search)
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
    catalog: Annotated[StandardDataCatalog, Depends(get_standard_data_catalog)],
) -> object:
    return _execute(lambda: catalog.get_item(item_code))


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
        LiveStandardDataService,
        Depends(get_live_standard_data_service),
    ],
    _principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.query(
            item_code,
            limit=payload.limit,
            index_scope=payload.index_scope,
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
    data_layer: str | None = None,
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
                data_layer=data_layer,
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
    summary="查询连接器来源包 API 目录",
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


@router.put(
    "/source-connectors/{connector_code}/configuration",
    response_model=DataSourceCatalogRead,
    responses=_ERROR_RESPONSES,
    summary="配置连接器数据来源",
)
def configure_source(
    connector_code: str,
    payload: DataSourceConfiguration,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.configure_source(
            connector_code,
            ConfigureSourceRequest(**_source_secret_payload(payload)),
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
    "/sources/{source_id}/enabled",
    response_model=DataSourceCatalogRead,
    responses=_ERROR_RESPONSES,
    summary="启用或禁用数据来源",
)
def set_source_enabled(
    source_id: str,
    payload: DataSourceEnabledUpdate,
    service: Annotated[DataCatalogService, Depends(get_data_platform_catalog_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.set_source_enabled(
            source_id,
            SetSourceEnabledRequest(**payload.model_dump()),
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
