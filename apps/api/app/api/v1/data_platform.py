"""标准数据产品目录与来源控制面的 HTTP API。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated, Any, Never

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_source_control_service,
    get_standard_data_catalog,
)
from app.application.source_control import SourceControlConflictError, SourceControlService
from app.application.source_control_contracts import (
    CatalogCursorError,
    CatalogNotFoundError,
    CatalogPageRequest,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
    ConfigureSourceRequest,
    SetSourceEnabledRequest,
    SourceCatalogFilter,
    SourceConnectionTestRequest,
)
from app.application.standard_data_catalog import (
    StandardDataCatalog,
    StandardDataItemNotFoundError,
)
from app.schemas.data_platform import (
    DataPlatformErrorResponse,
    DataSourceCatalogRead,
    DataSourceConfiguration,
    DataSourceEnabledUpdate,
    DataSourcePageRead,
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
    except CatalogNotFoundError as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))
    except SourceControlConflictError as exc:
        _raise_error(status.HTTP_409_CONFLICT, "release_conflict", str(exc))
    except CatalogCursorError as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_cursor", str(exc))
    except CatalogValidationError as exc:
        _raise_error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_request", str(exc))
    except CatalogServiceUnavailableError as exc:
        _raise_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "service_unavailable",
            str(exc),
        )
    except StandardDataItemNotFoundError as exc:
        _raise_error(status.HTTP_404_NOT_FOUND, "resource_not_found", str(exc))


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


@router.get(
    "/source-connectors",
    response_model=tuple[SourceConnectorRead, ...],
    responses=_ERROR_RESPONSES,
    summary="查询可用来源连接器",
)
def list_source_connectors(
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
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
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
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
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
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
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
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
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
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
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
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
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.set_source_enabled(
            source_id,
            SetSourceEnabledRequest(**payload.model_dump()),
            principal,
        )
    )


@router.post(
    "/sources/{source_id}/health-check",
    response_model=SourceHealthCheckBatchRead,
    responses=_ERROR_RESPONSES,
    summary="执行来源健康检查",
)
def run_source_health_check(
    source_id: str,
    payload: SourceHealthCheckCreate,
    service: Annotated[SourceControlService, Depends(get_source_control_service)],
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
) -> object:
    return _execute(
        lambda: service.run_source_health_check(
            source_id,
            principal,
        )
    )
