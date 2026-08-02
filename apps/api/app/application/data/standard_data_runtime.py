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
) -> tuple[tuple[str, Mapping[str, object]], ...]:
    """生成目录内固定 API 的对象级调用计划，不向调用方暴露任意包方法。"""

    bindings = tuple(
        binding for binding in item.sources if binding.connector_code == connector_code
    )
    requested_objects = tuple(dict.fromkeys(object_ids))
    plans: list[tuple[str, Mapping[str, object]]] = []
    for binding in bindings:
        api = binding.api_name
        if (
            item.update_policy.object_id_parameter == "api_name"
            and requested_objects
            and api not in requested_objects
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

    grouped: dict[str, list[dict[str, object]]] = {}
    for api_name, parameters in standard_package_request_plans(
        item,
        connector_code=connector_code,
        start=start,
        end=end,
        object_ids=object_ids,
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
    document = {
        "schema_version": 1,
        "item_code": item.code,
        "connector_code": connector_code,
        "fetched_at": fetched_at.astimezone(UTC).isoformat(),
        "payloads": {
            key: [{name: _json_value(value) for name, value in row.items()} for row in rows]
            for key, rows in sorted(grouped.items())
        },
    }
    body = json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return body, sum(len(rows) for rows in grouped.values())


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
                "该标准数据使用数据库缓存，请通过标准数据读取接口按缓存规则查询，不能使用实时直取接口。"
            )
        bindings = item.sources
        primary_binding = bindings[0]
        connector_code = ConnectorCode(primary_binding.connector_code)
        with self._uow_factory() as unit_of_work:
            sources = tuple(
                source
                for source in unit_of_work.sources.list_by_connector(connector_code)
                if not source.is_retired
            )
            definitions = tuple(
                definition
                for definition in unit_of_work.source_connectors.list_revisions(connector_code)
                if any(source.connector_revision == definition.revision for source in sources)
            )
        if not sources:
            raise StandardDataSourceUnavailableError(
                f"尚未配置可用的 {primary_binding.package_name} 外部数据源。",
                item_code=item.code,
                stage="select_source",
                connector_code=primary_binding.connector_code,
            )
        source = sorted(
            sources,
            key=lambda candidate: (
                candidate.health_status.value != "healthy",
                -(candidate.last_checked_at.timestamp() if candidate.last_checked_at else 0),
                candidate.source_key.value,
            ),
        )[0]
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
        selected_binding = None
        converted: tuple[dict[str, object], ...] = ()
        failures: list[dict[str, object]] = []
        try:
            credentials = resolve_connector_credentials(
                definition,
                self._credentials,
                source.credential_ref,
            )
            client = self._packages.open_client(connector_code, credentials)
            for binding in bindings:
                api = getattr(client, binding.api_name, None)
                if not callable(api):
                    failures.append(
                        {
                            "api_name": binding.api_name,
                            "stage": "resolve_api",
                            "message": "当前来源包中不存在该 API。",
                        }
                    )
                    continue
                if binding.api_name == "stock_zh_index_spot_em":
                    parameters: Mapping[str, object] = {"symbol": index_scope}
                elif binding.api_name == "fund_etf_category_sina":
                    parameters = {"symbol": "ETF基金"}
                else:
                    parameters = {}
                try:
                    raw = api(**parameters)
                    fetched_at = self._clock().astimezone(UTC)
                    converted = convert_standard_data(
                        item.code,
                        {f"{binding.connector_code}.{binding.api_name}": raw},
                        fetched_at=fetched_at,
                    )
                except Exception as error:
                    failures.append(
                        {
                            "api_name": binding.api_name,
                            "stage": "request_or_convert",
                            "original_error_type": type(error).__name__,
                            "original_error_message": _safe_error_message(error),
                            "request_parameters": parameters,
                        }
                    )
                    continue
                if converted:
                    selected_binding = binding
                    break
                failures.append(
                    {
                        "api_name": binding.api_name,
                        "stage": "convert",
                        "message": "原始 API 未返回可用标准数据。",
                        "request_parameters": parameters,
                    }
                )
            if selected_binding is None:
                raise StandardDataSourceUnavailableError(
                    f"{primary_binding.package_name} 实时行情接口均不可用。",
                    item_code=item.code,
                    stage="request_source_api",
                    connector_code=connector_code.value,
                    attempts=failures,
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
        assert selected_binding is not None
        return LiveStandardDataResult(
            item_code=item.code,
            source_id=source.id,
            connector_code=selected_binding.connector_code,
            api_name=selected_binding.api_name,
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
)
