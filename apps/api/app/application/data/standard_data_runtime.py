"""实时标准数据的来源包调用服务。"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.data.credential_resolution import (
    CredentialResolutionError,
    SourceCredentialResolver,
    resolve_connector_credentials,
)
from app.application.data.source_packages import SourcePackageRegistry
from app.application.data.standard_data_catalog import (
    StandardDataCatalog,
    StandardDataItem,
    StandardDataItemNotFoundError,
)
from app.application.data.standard_data_converters import (
    StandardDataConversionError,
    convert_standard_data,
)
from app.application.data.unit_of_work import DataPlatformUnitOfWorkFactory
from app.domain.data import ConnectorCode

_SECRET_PATTERN = re.compile(
    r"(?i)(access[_-]?token|api[_-]?key|token|secret|password)(\s*[:=]\s*)([^\s,;；]+)"
)


def _safe_error_message(error: BaseException) -> str:
    """保留上游原文，同时避免常见凭证值进入 API 响应。"""

    message = str(error).strip() or repr(error)
    return _SECRET_PATTERN.sub(r"\1\2<已隐藏>", message)[:4_000]


def _safe_diagnostic_value(name: str, value: object) -> object:
    if any(secret in name.lower() for secret in ("token", "secret", "password", "api_key")):
        return "<已隐藏>"
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): _safe_diagnostic_value(str(key), item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_safe_diagnostic_value(name, item) for item in value]
    return str(value)


class StandardDataRuntimeError(RuntimeError):
    """标准数据通用运行时错误，携带可安全返回给调用方的诊断上下文。"""

    def __init__(
        self,
        message: str,
        *,
        item_code: str | None = None,
        stage: str | None = None,
        connector_code: str | None = None,
        api_name: str | None = None,
        request_parameters: Mapping[str, object] | None = None,
        original_error: BaseException | None = None,
        attempts: Sequence[Mapping[str, object]] = (),
    ) -> None:
        super().__init__(message)
        diagnostics: dict[str, object] = {}
        for name, value in (
            ("item_code", item_code),
            ("stage", stage),
            ("connector_code", connector_code),
            ("api_name", api_name),
        ):
            if value is not None:
                diagnostics[name] = value
        if request_parameters is not None:
            diagnostics["request_parameters"] = _safe_diagnostic_value(
                "request_parameters", request_parameters
            )
        if original_error is not None:
            diagnostics["original_error_type"] = type(original_error).__name__
            diagnostics["original_error_message"] = _safe_error_message(original_error)
        if attempts:
            diagnostics["attempts"] = _safe_diagnostic_value("attempts", attempts)
        self.diagnostics = diagnostics


class StandardDataRequestError(StandardDataRuntimeError):
    pass


class StandardDataSourceUnavailableError(StandardDataRuntimeError):
    pass


def _date_range(start: datetime, end: datetime) -> dict[str, str]:
    return {
        "start_date": start.strftime("%Y%m%d"),
        "end_date": end.strftime("%Y%m%d"),
    }


def standard_package_request_plans(
    item: StandardDataItem,
    *,
    connector_code: str,
    start: datetime,
    end: datetime,
    object_ids: Sequence[str] = (),
    api_names: Sequence[str] | None = None,
) -> tuple[tuple[str, Mapping[str, object]], ...]:
    """生成目录内固定 API 的对象级调用计划，不向调用方暴露任意包方法。"""

    bindings = tuple(
        binding
        for binding in item.sources
        if binding.connector_code == connector_code
        and (api_names is None or binding.api_name in api_names)
    )
    requested_objects = tuple(dict.fromkeys(object_ids))
    api_aliases = {
        "cn_gdp": ("cn_gdp", "macro_china_gdp"),
        "cn_cpi": ("cn_cpi", "macro_china_cpi"),
        "cn_pmi": ("cn_pmi", "macro_china_pmi"),
    }
    requested_apis = {
        api_name
        for requested in requested_objects
        for api_name in api_aliases.get(requested, (requested,))
    }
    plans: list[tuple[str, Mapping[str, object]]] = []
    for binding in bindings:
        api = binding.api_name
        if (
            item.update_policy.object_id_parameter == "api_name"
            and requested_objects
            and api not in requested_apis
        ):
            continue
        if api == "stock_basic":
            for list_status in ("L", "D", "P", "G"):
                plans.append((api, {"exchange": "", "list_status": list_status}))
            continue
        elif api == "trade_cal":
            for exchange in requested_objects:
                plans.append((api, {"exchange": exchange, **_date_range(start, end)}))
            continue
        elif api == "fund_basic":
            for market in ("E", "O"):
                for status in ("L", "D", "I"):
                    plans.append((api, {"market": market, "status": status}))
            continue
        elif api == "index_classify":
            parameters = {"level": "L1", "src": "SW2021"}
        elif api == "index_basic":
            # 该接口的低配额度通常限制为每分钟一次；空参数一次读取全部可见市场，
            # 避免按市场连续调用，导致同一分区的后续来源请求被限流。
            parameters = {}
        elif api == "index_weight":
            for index_code in requested_objects:
                plans.append((api, {"index_code": index_code, **_date_range(start, end)}))
            continue
        elif api == "index_daily":
            for index_code in requested_objects:
                plans.append((api, {"ts_code": index_code, **_date_range(start, end)}))
            continue
        elif api == "dividend":
            # 对象级读取优先使用 ts_code，避免按日期扫描全市场公司行动。
            for ts_code in requested_objects:
                plans.append((api, {"ts_code": ts_code}))
            continue
        elif api in {"namechange", "forecast", "express", "income", "balancesheet", "cashflow"}:
            # 这些接口的 start_date/end_date 是公告日期，而标准项分别按名称生效日或
            # 报告期读取。直接透传标准区间会漏掉区间内生效、但在区间外公告的版本。
            # 单证券接口按官方支持的 ts_code 拉取完整历史，再由标准层按查询时间过滤。
            for ts_code in requested_objects:
                plans.append((api, {"ts_code": ts_code}))
            continue
        elif api in {"cn_gdp", "cn_cpi", "cn_pmi"}:
            parameters = {}
        elif api in {"shibor", "shibor_lpr"}:
            parameters = _date_range(start, end)
        elif api == "rate_interbank":
            for indicator in requested_objects:
                plans.append(
                    (
                        api,
                        {
                            "market": "上海银行同业拆借市场",
                            "symbol": "Shibor人民币",
                            "indicator": indicator,
                        },
                    )
                )
            continue
        elif api == "stock_zh_a_hist":
            for ts_code in requested_objects:
                plans.append(
                    (
                        api,
                        {
                            "symbol": ts_code.split(".")[0],
                            "period": "daily",
                            "adjust": "",
                            **_date_range(start, end),
                        },
                    )
                )
            continue
        elif api in {
            "daily",
            "daily_basic",
            "adj_factor",
            "fina_indicator",
            "income",
            "balancesheet",
            "cashflow",
            "fund_daily",
            "fund_nav",
            "fund_adj",
            "suspend_d",
            "stk_limit",
            "moneyflow",
            "margin_detail",
            "share_float",
            "anns_d",
        }:
            for ts_code in requested_objects:
                plans.append((api, {"ts_code": ts_code, **_date_range(start, end)}))
            continue
        elif api.startswith("macro_") or api in {
            "stock_info_a_code_name",
            "index_member_all",
        }:
            parameters = {}
        else:
            parameters = _date_range(start, end)
        plans.append((api, parameters))
    return tuple(plans)


_FULL_HISTORY_ENTITY_APIS = frozenset(
    {
        "namechange",
        "forecast",
        "express",
        "income",
        "balancesheet",
        "cashflow",
        "dividend",
    }
)


def validate_persisted_standard_request_plans(items: Sequence[StandardDataItem]) -> None:
    """启动时闭合 L2 分区策略与实际来源 API 请求边界。"""

    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = datetime(2027, 1, 1, tzinfo=UTC)
    for item in items:
        strategy = item.storage_strategy
        if item.update_policy.storage_mode != "persisted" or strategy is None:
            continue
        if item.update_policy.object_id_parameter == "exchange":
            object_id = "SSE"
        elif item.update_policy.object_id_parameter == "index_code":
            object_id = "000300.SH"
        else:
            object_id = "000001.SZ"
        object_ids = (object_id,) if item.update_policy.requires_object_ids else ()
        connectors = {binding.connector_code for binding in item.sources}
        for connector_code in connectors:
            bindings = tuple(
                binding for binding in item.sources if binding.connector_code == connector_code
            )
            plans = standard_package_request_plans(
                item,
                connector_code=connector_code,
                start=start,
                end=end,
                object_ids=object_ids,
            )
            if not plans:
                raise ValueError(f"{item.code} 未生成可执行的 {connector_code} 来源请求。")
            if {api_name for api_name, _parameters in plans} != {
                binding.api_name for binding in bindings
            }:
                raise ValueError(f"{item.code} 的来源绑定与实际请求 API 不一致。")
            for api_name, parameters in plans:
                if strategy.coverage_mode == "partition" and api_name not in (
                    _FULL_HISTORY_ENTITY_APIS
                ):
                    if not {"start_date", "end_date"} <= set(parameters):
                        raise ValueError(f"{item.code}/{api_name} 的固定时间分区无法下推日期范围。")
                if not object_ids:
                    continue
                parameter_name = {
                    "trade_cal": "exchange",
                    "index_weight": "index_code",
                    "index_daily": "ts_code",
                    "stock_zh_a_hist": "symbol",
                }.get(api_name, "ts_code")
                expected_value = (
                    object_id.split(".")[0] if api_name == "stock_zh_a_hist" else object_id
                )
                if parameters.get(parameter_name) != expected_value:
                    raise ValueError(f"{item.code}/{api_name} 未按 {parameter_name} 下推对象身份。")


validate_persisted_standard_request_plans(StandardDataCatalog().list_items())


def _records(value: object) -> list[dict[str, object]]:
    if value is None:
        return []
    if hasattr(value, "to_dict"):
        records = value.to_dict(orient="records")
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        records = list(value)
    else:
        raise StandardDataSourceUnavailableError("来源包返回值不是 DataFrame 或行列表。")
    if not all(isinstance(row, Mapping) for row in records):
        raise StandardDataSourceUnavailableError("来源包返回值包含无法识别的行。")
    return [dict(row) for row in records]


def _json_value(value: object) -> object:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, (datetime,)):
        return value.astimezone(UTC).isoformat() if value.tzinfo else value.isoformat()
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        return _json_value(value.item())
    return str(value)


def fetch_standard_package_payload_bundle(
    item: StandardDataItem,
    *,
    connector_code: str,
    client: object,
    start: datetime,
    end: datetime,
    fetched_at: datetime,
    object_ids: Sequence[str] = (),
) -> tuple[bytes, int]:
    """调用固定包 API 并生成只在本次物化内存活的 JSON 输入。"""

    grouped = fetch_standard_package_payloads(
        item,
        connector_code=connector_code,
        client=client,
        start=start,
        end=end,
        object_ids=object_ids,
    )
    document = {
        "schema_version": 1,
        "item_code": item.code,
        "connector_code": connector_code,
        "fetched_at": fetched_at.astimezone(UTC).isoformat(),
        "payloads": grouped,
    }
    body = json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return body, sum(len(rows) for rows in grouped.values())


def fetch_standard_package_payloads(
    item: StandardDataItem,
    *,
    connector_code: str,
    client: object,
    start: datetime,
    end: datetime,
    object_ids: Sequence[str] = (),
    api_names: Sequence[str] | None = None,
) -> dict[str, list[dict[str, object]]]:
    """调用固定包 API，返回可直接写入 L1 Parquet 的解析后来源行。"""

    grouped: dict[str, list[dict[str, object]]] = {}
    for api_name, parameters in standard_package_request_plans(
        item,
        connector_code=connector_code,
        start=start,
        end=end,
        object_ids=object_ids,
        api_names=api_names,
    ):
        api = getattr(client, api_name, None)
        if not callable(api):
            raise StandardDataSourceUnavailableError(
                f"当前来源包不包含运行定义要求的 {api_name} API。",
                item_code=item.code,
                stage="resolve_api",
                connector_code=connector_code,
                api_name=api_name,
                request_parameters=parameters,
            )
        try:
            rows = _records(api(**parameters))
        except StandardDataSourceUnavailableError:
            raise
        except Exception as error:
            detail = str(error)
            if "频率超限" in detail:
                reason = "接口调用频率已超过当前数据源套餐限额"
            elif "权限" in detail:
                reason = "当前数据源凭证没有该接口的访问权限"
            else:
                reason = f"来源包返回 {type(error).__name__} 异常"
            raise StandardDataSourceUnavailableError(
                f"{connector_code}.{api_name} 请求失败：{reason}。",
                item_code=item.code,
                stage="request_source_api",
                connector_code=connector_code,
                api_name=api_name,
                request_parameters=parameters,
                original_error=error,
            ) from error
        contextual_rows = [
            {
                **row,
                **{
                    f"__request_{name}": value
                    for name, value in parameters.items()
                    if isinstance(value, (str, int, float, bool))
                },
            }
            for row in rows
        ]
        grouped.setdefault(f"{connector_code}.{api_name}", []).extend(contextual_rows)
    if not grouped:
        raise StandardDataSourceUnavailableError(
            f"{item.name} 没有配置可由 {connector_code} 执行的固定 API。",
            item_code=item.code,
            stage="build_request_plan",
            connector_code=connector_code,
        )
    return {
        key: [{name: _json_value(value) for name, value in row.items()} for row in rows]
        for key, rows in sorted(grouped.items())
    }


@dataclass(frozen=True, slots=True)
class LiveStandardDataResult:
    item_code: str
    source_id: str
    connector_code: str
    api_name: str
    fetched_at: datetime
    rows: tuple[dict[str, object], ...]
    row_count: int
    truncated: bool


class LiveStandardDataService:
    """只执行目录中明确标记为 live 的固定 API，不提供任意包调用入口。"""

    def __init__(
        self,
        *,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        package_registry: SourcePackageRegistry,
        credential_resolver: SourceCredentialResolver,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._uow_factory = unit_of_work_factory
        self._packages = package_registry
        self._credentials = credential_resolver
        self._clock = clock or (lambda: datetime.now(UTC))
        self._catalog = StandardDataCatalog()

    def query(
        self,
        item_code: str,
        *,
        limit: int,
        index_scope: str = "沪深重要指数",
    ) -> LiveStandardDataResult:
        if not 1 <= limit <= 5_000:
            raise StandardDataRequestError("limit 必须在 1 到 5000 之间。")
        try:
            item = self._catalog.get_item(item_code)
        except StandardDataItemNotFoundError as error:
            raise StandardDataRequestError(str(error)) from None
        if item.update_policy.storage_mode != "live":
            raise StandardDataRequestError(
                "该标准数据采用正式分层存储，请通过标准数据读取接口按需物化并读取 "
                "Snapshot，不能使用实时直取接口。"
            )
        if len(item.sources) != 1:
            raise StandardDataRequestError("实时标准数据必须绑定唯一固定 API。")
        primary_binding = item.sources[0]
        connector_code = ConnectorCode(primary_binding.connector_code)
        with self._uow_factory() as unit_of_work:
            sources = tuple(unit_of_work.sources.list_by_connector(connector_code))
            definitions = tuple(
                definition
                for definition in unit_of_work.source_connectors.list_revisions(connector_code)
                if any(source.connector_revision == definition.revision for source in sources)
            )
        if not sources:
            raise StandardDataSourceUnavailableError(
                f"尚未配置固定的 {primary_binding.package_name} 外部数据源。",
                item_code=item.code,
                stage="select_source",
                connector_code=primary_binding.connector_code,
            )
        if len(sources) != 1:
            raise StandardDataSourceUnavailableError(
                f"{primary_binding.package_name} 存在多份数据源配置，违反固定单实例约束。",
                item_code=item.code,
                stage="select_source",
                connector_code=primary_binding.connector_code,
            )
        source = sources[0]
        if not source.enabled:
            raise StandardDataSourceUnavailableError(
                f"{item.name} 的固定数据源 {primary_binding.package_name} 已禁用，"
                "无法拉取新的实时数据；系统不会切换到其他来源。",
                item_code=item.code,
                stage="source_disabled",
                connector_code=primary_binding.connector_code,
                api_name=primary_binding.api_name,
            )
        definition = next(
            (
                candidate
                for candidate in definitions
                if candidate.revision == source.connector_revision
            ),
            None,
        )
        if definition is None:
            raise StandardDataSourceUnavailableError(
                "外部数据源的连接器定义不存在。",
                item_code=item.code,
                stage="select_source",
                connector_code=connector_code.value,
            )
        fetched_at = self._clock().astimezone(UTC)
        converted: tuple[dict[str, object], ...] = ()
        try:
            credentials = resolve_connector_credentials(
                definition,
                self._credentials,
                source.credential_ref,
            )
            client = self._packages.open_client(connector_code, credentials)
            api = getattr(client, primary_binding.api_name, None)
            if not callable(api):
                raise StandardDataSourceUnavailableError(
                    f"当前来源包中不存在 {primary_binding.api_name} API。",
                    item_code=item.code,
                    stage="resolve_api",
                    connector_code=connector_code.value,
                    api_name=primary_binding.api_name,
                )
            parameters: Mapping[str, object] = (
                {"symbol": index_scope}
                if primary_binding.api_name == "stock_zh_index_spot_em"
                else {}
            )
            raw = api(**parameters)
            fetched_at = self._clock().astimezone(UTC)
            converted = convert_standard_data(
                item.code,
                {f"{primary_binding.connector_code}.{primary_binding.api_name}": raw},
                fetched_at=fetched_at,
            )
            if not converted:
                raise StandardDataSourceUnavailableError(
                    f"{primary_binding.package_name}.{primary_binding.api_name} "
                    "未返回可用标准数据。",
                    item_code=item.code,
                    stage="convert",
                    connector_code=connector_code.value,
                    api_name=primary_binding.api_name,
                    request_parameters=parameters,
                )
        except StandardDataRuntimeError:
            raise
        except CredentialResolutionError as error:
            raise StandardDataSourceUnavailableError(
                "外部数据源凭证无法读取。",
                item_code=item.code,
                stage="resolve_credentials",
                connector_code=connector_code.value,
                original_error=error,
            ) from error
        except StandardDataConversionError as error:
            raise StandardDataSourceUnavailableError(
                f"外部数据结构无法转换为标准数据：{error}",
                item_code=item.code,
                stage="convert",
                connector_code=connector_code.value,
                original_error=error,
            ) from error
        except Exception as error:
            raise StandardDataSourceUnavailableError(
                f"{primary_binding.package_name} 实时数据请求失败：{type(error).__name__}。",
                item_code=item.code,
                stage="open_source_client",
                connector_code=connector_code.value,
                original_error=error,
            ) from error
        return LiveStandardDataResult(
            item_code=item.code,
            source_id=source.id,
            connector_code=primary_binding.connector_code,
            api_name=primary_binding.api_name,
            fetched_at=fetched_at,
            rows=converted[:limit],
            row_count=min(len(converted), limit),
            truncated=len(converted) > limit,
        )


__all__ = (
    "fetch_standard_package_payload_bundle",
    "LiveStandardDataResult",
    "LiveStandardDataService",
    "StandardDataRequestError",
    "StandardDataRuntimeError",
    "StandardDataSourceUnavailableError",
    "standard_package_request_plans",
    "validate_persisted_standard_request_plans",
)
