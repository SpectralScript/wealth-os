"""标准数据产品目录与来源控制面的 HTTP API。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import Annotated, Any, Literal, Never

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, status
from starlette.responses import Response

from app.api.dependencies.data_platform import (
    get_data_platform_principal,
    get_factor_lifecycles,
    get_fixed_data_browser,
    get_input_configurations,
    get_source_control_service,
    get_standard_data_catalog,
)
from app.api.dependencies.market_trend import get_market_trend_settings
from app.api.schemas.factor_catalog import FACTOR_IDENTIFIER_PATTERN
from app.api.schemas.factor_lifecycle import FactorLifecycleListRead
from app.api.schemas.factor_publications import FactorPublicationDetail, FactorPublicationSummary
from app.api.schemas.factor_research import FactorPreviewSelectionCreate, FactorResearchRead
from app.api.schemas.factor_values import FactorValuesRead
from app.api.schemas.input_configuration import (
    DatasetMaterializationRead,
    InputConfigurationCreate,
    InputConfigurationOptionsRead,
    InputConfigurationPageRead,
    InputConfigurationRead,
)
from app.api.schemas.input_inspection import InputInspectionRead
from app.api.schemas.prediction_research import (
    IndustryForecastRead,
    IndustryRankingRead,
    MarketDirectionResearchRead,
    MarketForecastRead,
    MarketRiskPredictionRead,
    ModelPublicationRead,
    StockRankingRead,
    StockReturnRead,
    StockRiskRead,
)
from app.application.factor_lifecycle import FactorLifecycles
from app.application.fixed_data import FixedDataBrowser, FixedDataCorruptionError
from app.application.input_configuration import (
    InputConfigurationConflictError,
    InputConfigurations,
)
from app.application.quant_gateway import (
    FactorPublicationKind,
    QuantFactorPage,
    QuantFixedDataQuery,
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
from app.infrastructure.wealth_quant.contracts.market import chart_period_start
from app.infrastructure.wealth_quant.market_chart import (
    CHART_HISTORY_FIRST,
    ChartBarPeriod,
    chart_followup_end,
    chart_history_start,
    chart_warmup_start,
    completed_chart_through,
    project_chart_rows,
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
from app.schemas.fixed_data import (
    FixedDataPageRead,
    FixedDataPreviewCreate,
    FixedDataPreviewRead,
    FixedDataVersionRead,
    MarketChartHistoryRead,
    MarketChartRead,
)
from app.schemas.market_trend import MarketTrendParameters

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
    except FixedDataCorruptionError as exc:
        _raise_error(status.HTTP_409_CONFLICT, "fixed_data_invalid", str(exc))
    except InputConfigurationConflictError as exc:
        _raise_error(status.HTTP_409_CONFLICT, "input_configuration_blocked", str(exc))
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


InputService = Annotated[InputConfigurations, Depends(get_input_configurations)]
LifecycleService = Annotated[FactorLifecycles, Depends(get_factor_lifecycles)]
InputPrincipal = Annotated[CatalogPrincipal, Depends(get_data_platform_principal)]


PublishedVersion = Annotated[str | None, Query(pattern=r"^sha256:[0-9a-f]{64}$")]


@router.get(
    "/model-publications", response_model=list[ModelPublicationRead], summary="查看已发布模型版本"
)
def model_publications(
    service: InputService, principal: InputPrincipal, response: Response,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.model_publications(principal))


@router.get(
    "/industry-forecast",
    response_model=IndustryForecastRead,
    summary="查看行业收益及截面排序",
)
def industry_forecast(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(
        lambda: service.industry_forecast(principal, horizon, sample_date, version=version)
    )


@router.get(
    "/industry-ranking",
    response_model=IndustryRankingRead,
    summary="查看行业横截面排序、样本外对照和模拟组合",
)
def industry_ranking(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 10, sample_date: date | None = None,
    version: PublishedVersion = None,
    round_trip_cost_bps: Annotated[float, Query(ge=0, le=1000)] = 10.0,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.industry_ranking(
        principal, horizon, sample_date, round_trip_cost_bps, version=version,
    ))


@router.get(
    "/stock-ranking",
    response_model=StockRankingRead,
    summary="查看全市场股票超额收益与排序研究",
)
def stock_ranking(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.stock_ranking(
        principal, horizon, sample_date, version=version,
    ))


@router.get(
    "/industry-stock-ranking",
    response_model=StockRankingRead,
    summary="查看申万一级行业内股票预测及同行排名",
)
def industry_stock_ranking(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
    history: Literal["observed", "restated"] = "observed",
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.stock_ranking(
        principal, horizon, sample_date, industry_history=history, version=version,
    ))


@router.get(
    "/stock-return-forecast",
    response_model=StockReturnRead,
    summary="查看个股直接与三级绝对收益预测及同样本误差",
)
def stock_return_forecast(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
    history: Literal["observed", "restated"] = "observed",
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.stock_return_forecast(
        principal, horizon, sample_date, history=history, version=version,
    ))


@router.get(
    "/stock-risk-forecast",
    response_model=StockRiskRead,
    summary="查看个股下行风险及历史校准",
)
def stock_risk_forecast(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
    loss_threshold: Annotated[float | None, Query(gt=-1, lt=0)] = None,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.stock_risk_forecast(
        principal, horizon, sample_date, loss_threshold=loss_threshold,
        version=version,
    ))


@router.get(
    "/market-forecast",
    response_model=MarketForecastRead,
    summary="查看中证全指收益预测及样本外对照",
)
def market_forecast(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(
        lambda: service.market_forecast(principal, horizon, sample_date, version=version)
    )


@router.get(
    "/market-direction",
    response_model=MarketDirectionResearchRead,
    summary="查看已发布的宽基市场上涨概率及样本外评价",
)
def market_direction(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(
        lambda: service.market_direction(principal, horizon, sample_date, version=version)
    )


@router.get(
    "/market-risk",
    response_model=MarketRiskPredictionRead,
    summary="查看中证全指收益分布和市场风险预测",
)
def market_risk_forecast(
    service: InputService, principal: InputPrincipal, response: Response,
    horizon: int = 20, sample_date: date | None = None,
    version: PublishedVersion = None,
    loss_threshold: Annotated[float | None, Query(gt=-1, lt=0)] = None,
) -> object:
    response.headers["Cache-Control"] = "private, no-store"
    return _execute(lambda: service.market_risk_forecast(
        principal, horizon, sample_date, loss_threshold, version=version,
    ))

@router.get(
    "/input-configurations/options",
    response_model=InputConfigurationOptionsRead,
    responses=_ERROR_RESPONSES,
    summary="查看输入定义与当前构建阻断",
)
def input_configuration_options(
    service: InputService,
    principal: InputPrincipal,
    reference_id: Annotated[str | None, Query(min_length=1, max_length=36)] = None,
) -> object:
    if reference_id is None:
        return _execute(lambda: service.options(principal))
    return _execute(lambda: service.options(principal, reference_id))


@router.get(
    "/input-configurations",
    response_model=InputConfigurationPageRead,
    responses=_ERROR_RESPONSES,
    summary="分页查看本人的冻结配置",
)
def input_configurations(
    service: InputService,
    principal: InputPrincipal,
    cursor: Annotated[str, Query(max_length=36, pattern=r"^[a-zA-Z0-9-]*$")] = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
) -> object:
    return _execute(lambda: service.list(principal, cursor, limit))


@router.post(
    "/input-configurations",
    response_model=InputConfigurationRead,
    response_model_exclude_unset=True,
    responses=_ERROR_RESPONSES,
    summary="冻结精确来源与输入选择",
)
def freeze_input_configuration(
    payload: InputConfigurationCreate, service: InputService, principal: InputPrincipal
) -> object:
    def perform() -> object:
        try:
            request = payload.to_domain()
        except ValueError as error:
            raise CatalogValidationError(str(error)) from error
        return service.freeze(principal, request)

    return _execute(perform)


@router.get(
    "/input-configurations/{configuration_id}",
    response_model=InputConfigurationRead,
    response_model_exclude_unset=True,
    responses=_ERROR_RESPONSES,
    summary="核对并回读同一冻结输入",
)
def get_input_configuration(
    configuration_id: str, service: InputService, principal: InputPrincipal
) -> object:
    return _execute(lambda: service.get(principal, configuration_id))


@router.post(
    "/input-configurations/{configuration_id}/materialize",
    response_model=DatasetMaterializationRead,
    responses=_ERROR_RESPONSES,
    summary="检查冻结配置的 Dataset 执行准入",
)
def materialize_input_configuration(
    configuration_id: str,
    service: InputService,
    principal: InputPrincipal,
    key: Annotated[
        str | None,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ] = None,
) -> object:
    return _execute(lambda: service.materialize(principal, configuration_id, key))


@router.post(
    "/factor-previews/{factor}",
    response_model=FactorResearchRead,
    responses=_ERROR_RESPONSES,
    summary="请求 Wealth Quant 动态评估当前授权因子样本",
)
def preview_factor(
    factor: Annotated[str, Path(max_length=128, pattern=FACTOR_IDENTIFIER_PATTERN)],
    service: InputService,
    principal: InputPrincipal,
    selection: FactorPreviewSelectionCreate | None = None,
) -> object:
    from app.infrastructure.wealth_quant.factor_preview_refresh import remember_factor_preview

    object_type = selection.object_type if selection else None
    horizon = selection.horizon if selection else None
    result = _execute(lambda: service.preview_factor(
        principal, factor,
        object_type=object_type,
        horizon=horizon,
        defer_market=True,
    ))
    if result["state"] != "unsupported":
        pending = result["state"] == "pending"
        scheduled = remember_factor_preview(
            principal, factor, object_type=object_type,
            schedule=pending or result.get("sample_profile") in {"recent", "sampled"},
            quick=pending,
        )
        if pending and not scheduled:
            _raise_error(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "service_unavailable",
                "因子评估暂未完成，请稍后重试。",
            )
        if result.get("sample_profile") in {"sampled", "recent"} and not pending:
            result["expansion"] = "running" if scheduled else "retry"
        if result.get("sample_profile") == "sampled" and not scheduled:
            result["message"] = "全市场评估暂未完成，当前可查看代表性样本。"
    if selection and selection.view == "report":
        return {**result, "rows": []}
    if selection and selection.view == "values":
        return {
            key: value for key, value in result.items()
            if key not in {"evaluation", "horizon_views", "evaluation_message", "feasibility"}
        }
    return result


@router.get(
    "/factor-publications/{kind}",
    response_model=list[FactorPublicationSummary],
    responses=_ERROR_RESPONSES,
    summary="浏览获授权的 Wealth Quant 因子研究发布",
)
def factor_publications(
    kind: FactorPublicationKind,
    service: InputService,
    principal: InputPrincipal,
    subject: Annotated[str | None, Query(max_length=128, pattern=FACTOR_IDENTIFIER_PATTERN)] = None,
) -> object:
    return _execute(lambda: service.factor_publications(principal, kind, subject=subject))


@router.get(
    "/factor-publications/{kind}/{identifier}",
    response_model=FactorPublicationDetail,
    responses=_ERROR_RESPONSES,
    summary="核对已发布的固定因子研究报告",
)
def factor_publication(
    kind: FactorPublicationKind,
    identifier: Annotated[str, Path(pattern=r"^sha256:[0-9a-f]{64}$")],
    service: InputService,
    principal: InputPrincipal,
) -> object:
    def respond() -> dict[str, Any]:
        reports = service.factor_publications(principal, kind, identifier=identifier)
        if not reports:
            raise CatalogNotFoundError("未找到当前授权范围内的因子研究报告。")
        report = reports[0]
        return {**report, kind: report["result"]}

    return _execute(respond)


@router.get(
    "/factor-lifecycles/{definition_id}",
    response_model=FactorLifecycleListRead,
    responses=_ERROR_RESPONSES,
    summary="查看因子定义的研究范围及阶段历史",
)
def factor_lifecycles(
    definition_id: Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]{0,119}$")],
    service: LifecycleService,
    principal: InputPrincipal,
) -> object:
    return _execute(lambda: service.list_for_factor(principal, definition_id))


@router.get(
    "/input-configurations/{configuration_id}/factor-values/{factor}",
    response_model=FactorValuesRead,
    responses=_ERROR_RESPONSES,
    summary="查看固定因子值及公开覆盖结果",
)
def get_factor_values(
    configuration_id: str,
    factor: Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]{0,99}$")],
    service: InputService,
    principal: InputPrincipal,
    start: Annotated[date | None, Query()] = None,
    end: Annotated[date | None, Query()] = None,
    symbols: Annotated[list[str] | None, Query(max_length=20)] = None,
    cursor: Annotated[str | None, Query(min_length=1, max_length=1024)] = None,
) -> object:
    def respond() -> Response:
        page = (
            QuantFactorPage(start, end, tuple(symbols or ()), cursor)
            if start is not None or end is not None or symbols or cursor is not None
            else None
        )
        values = (
            service.factor_values(principal, configuration_id, factor)
            if page is None
            else service.factor_values(principal, configuration_id, factor, page=page)
        )
        payload = FactorValuesRead.model_validate(values).model_dump_json().encode()
        if len(payload) > 64 * 1024:
            raise FixedDataCorruptionError("固定因子响应超过 64 KiB。")
        return Response(content=payload, media_type="application/json")

    return _execute(respond)


@router.get(
    "/input-configurations/{configuration_id}/inspection",
    response_model=InputInspectionRead,
    responses=_ERROR_RESPONSES,
    summary="检查冻结输入的就绪边界、来源血缘与本人影响绑定",
)
def inspect_input_configuration(
    configuration_id: str,
    service: InputService,
    principal: InputPrincipal,
    cursor: Annotated[str, Query(max_length=36, pattern=r"^[a-zA-Z0-9-]*$")] = "",
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
    run_cursor: Annotated[str, Query(max_length=36, pattern=r"^[a-zA-Z0-9-]*$")] = "",
) -> object:
    return _execute(
        lambda: service.inspect(
            principal, configuration_id, after=cursor, limit=limit, run_after=run_cursor
        )
    )


@router.post(
    "/input-configurations/{configuration_id}/readiness-checks",
    response_model=DatasetMaterializationRead,
    responses=_ERROR_RESPONSES,
    summary="经公共就绪门禁提交固定输入验证运行",
)
def check_input_configuration(
    configuration_id: str,
    service: InputService,
    principal: InputPrincipal,
    key: Annotated[
        str | None,
        Header(
            alias="Idempotency-Key",
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$",
        ),
    ] = None,
) -> object:
    return _execute(lambda: service.check(principal, configuration_id, key))


@router.get(
    "/standard-items",
    response_model=StandardDataItemPageRead,
    responses=_ERROR_RESPONSES,
    summary="查询标准数据、观察数据及外部文件契约",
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


@router.get(
    "/versions",
    response_model=FixedDataPageRead,
    responses=_ERROR_RESPONSES,
    summary="浏览已授权的固定数据版本",
)
def list_fixed_data_versions(
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    browser: Annotated[FixedDataBrowser, Depends(get_fixed_data_browser)],
    item_code: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = Query(default=None, max_length=2048),
) -> FixedDataPageRead:
    return FixedDataPageRead.model_validate(
        _execute(lambda: browser.list_versions(principal, item_code, limit, cursor))
    )


@router.get(
    "/versions/{reference_id}",
    response_model=FixedDataVersionRead,
    responses=_ERROR_RESPONSES,
    summary="读取精确数据版本的字段、修订和谱系",
)
def get_fixed_data_version(
    reference_id: str,
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    browser: Annotated[FixedDataBrowser, Depends(get_fixed_data_browser)],
) -> FixedDataVersionRead:
    return FixedDataVersionRead.model_validate(
        _execute(lambda: browser.describe(principal, reference_id))
    )


@router.get(
    "/versions/{reference_id}/market-chart",
    response_model=MarketChartRead,
    responses=_ERROR_RESPONSES,
    summary="读取单标的固定日线及同源指标",
)
def get_market_chart(
    reference_id: str,
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    browser: Annotated[FixedDataBrowser, Depends(get_fixed_data_browser)],
    symbol: Annotated[
        str, Query(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    ],
    start: date,
    end: date,
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
) -> MarketChartRead:
    def read() -> MarketChartRead:
        warmup = chart_warmup_start(start, "day", trend, chart_annotations=True)
        result = browser.market_series(
            principal,
            reference_id,
            symbol.upper(),
            start,
            end,
            warmup_days=max(0, (start - warmup).days),
        )
        return MarketChartRead.model_validate(
            {**result, "rows": project_chart_rows(result["rows"], trend=trend, visible_start=start)}
        )

    return _execute(read)


@router.get(
    "/versions/{reference_id}/market-chart/history",
    response_model=MarketChartHistoryRead,
    responses=_ERROR_RESPONSES,
    summary="按自然周期和日期游标读取固定版本 K 线",
)
def get_market_chart_history(
    reference_id: str,
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    browser: Annotated[FixedDataBrowser, Depends(get_fixed_data_browser)],
    symbol: Annotated[
        str, Query(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    ],
    before: date,
    period: ChartBarPeriod,
    trend: Annotated[MarketTrendParameters | None, Depends(get_market_trend_settings)],
) -> MarketChartHistoryRead:
    def read() -> MarketChartHistoryRead:
        detail = browser.describe(principal, reference_id)
        coverage_start = detail["business_time_start"]
        coverage_end = detail["business_time_end"]
        floor = date.fromisoformat(coverage_start[:10]) if coverage_start else CHART_HISTORY_FIRST
        boundary = date.fromisoformat(coverage_end[:10]) if coverage_end else before
        end = min(before, boundary)
        if end <= floor:
            raise CatalogValidationError("历史窗口须位于所选版本覆盖范围内。")
        start = chart_history_start(end - timedelta(days=1), period, floor)
        warmup = chart_warmup_start(
            start, period, trend, floor=floor, close_indicators=True, chart_annotations=True
        )
        # 形态与趋势只用同一固定版本内的后续行情确认，返回的 K 线仍在请求范围内。
        read_end = end
        if end < boundary and chart_period_start(end, period) == end:
            last_visible = end - timedelta(days=1)
            read_end = min(boundary, chart_followup_end(last_visible, period) + timedelta(days=1))
        result = browser.market_series(
            principal,
            reference_id,
            symbol.upper(),
            start,
            read_end,
            warmup_days=(start - warmup).days,
            chunked=True,
        )
        return MarketChartHistoryRead.model_validate(
            {
                **result,
                "rows": project_chart_rows(
                    result["rows"],
                    trend=trend,
                    visible_start=start,
                    visible_end=end,
                    period=period,
                    complete_through=completed_chart_through(read_end - timedelta(days=1), period),
                ),
                "next_before": start if start > floor else None,
            }
        )

    return _execute(read)


@router.post(
    "/versions/{reference_id}/preview",
    response_model=FixedDataPreviewRead,
    responses=_ERROR_RESPONSES,
    summary="有界预览固定版本；不触发采集或准备",
)
def preview_fixed_data_version(
    reference_id: str,
    payload: FixedDataPreviewCreate,
    principal: Annotated[CatalogPrincipal, Depends(get_data_platform_principal)],
    browser: Annotated[FixedDataBrowser, Depends(get_fixed_data_browser)],
) -> FixedDataPreviewRead:
    def query(version_id: str) -> QuantFixedDataQuery:
        return QuantFixedDataQuery(
            version_id=version_id,
            range_field=payload.range_field,
            range_start=payload.range_start,
            range_end=payload.range_end,
            columns=tuple(payload.columns),
            revision_view=payload.revision_view,
            symbol_field=payload.symbol_field,
            symbols=tuple(payload.symbols),
            as_of=payload.as_of,
        )

    return FixedDataPreviewRead.model_validate(
        _execute(
            lambda: browser.preview(principal, reference_id, query, payload.limit, payload.cursor)
        )
    )
