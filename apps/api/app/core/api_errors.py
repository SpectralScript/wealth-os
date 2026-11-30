"""跨业务 API 与后台探测共用的安全错误契约。"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final


@dataclass(frozen=True, slots=True)
class ErrorDefinition:
    title: str
    message: str
    category: str
    suggestion: str
    retryable: bool


@dataclass(frozen=True, slots=True)
class ApiErrorDetail:
    code: str
    title: str
    message: str
    category: str
    suggestion: str
    retryable: bool
    diagnostics: Mapping[str, object] = field(default_factory=dict)
    request_id: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "title": self.title,
            "message": self.message,
            "category": self.category,
            "suggestion": self.suggestion,
            "retryable": self.retryable,
            "diagnostics": dict(self.diagnostics),
            "request_id": self.request_id,
        }


_DEFAULT_DEFINITIONS: Final[dict[str, ErrorDefinition]] = {
    "request_failed": ErrorDefinition(
        "请求未完成",
        "暂时无法完成这项操作。",
        "request",
        "请检查填写内容和网络后重试。若仍失败，请提供请求编号并联系维护人员。",
        True,
    ),
    "validation_error": ErrorDefinition(
        "请求参数有误",
        "请求参数未通过校验。",
        "validation",
        "请按提示修改有误的字段，再重新提交。",
        False,
    ),
    "invalid_request": ErrorDefinition(
        "请求内容无效",
        "请求不符合当前接口要求。",
        "validation",
        "请检查必填字段、取值范围和对象状态后重试。",
        False,
    ),
    "permission_denied": ErrorDefinition(
        "权限不足",
        "当前账号没有执行此操作的权限。",
        "authorization",
        "请确认是否登录了正确的账号。如需访问权限，请联系管理员。",
        False,
    ),
    "resource_not_found": ErrorDefinition(
        "资源不存在",
        "目标资源不存在、已经删除或当前账号不可见。",
        "not_found",
        "请刷新列表，或检查链接和编号是否正确。",
        False,
    ),
    "conflict": ErrorDefinition(
        "操作发生冲突",
        "这条记录的状态已变化，本次操作未执行。",
        "conflict",
        "请刷新页面，查看最新状态后再确认。",
        False,
    ),
    "internal_error": ErrorDefinition(
        "系统暂时无法完成操作",
        "服务器处理请求时发生内部错误。",
        "internal",
        "请稍后重试。若仍失败，请提供请求编号并联系维护人员。",
        True,
    ),
    "service_unavailable": ErrorDefinition(
        "服务暂时不可用",
        "完成本次操作所需的服务当前不可用。",
        "service",
        "请检查服务运行状态后重试。",
        True,
    ),
    "source_unavailable": ErrorDefinition(
        "外部数据读取失败",
        "外部数据源或来源包当前无法提供所需数据。",
        "upstream",
        "请检查数据源配置、连接健康、接口权限和上游服务状态后重试。",
        True,
    ),
    "source_disabled": ErrorDefinition(
        "固定数据源已禁用",
        "标准数据绑定的固定数据源当前已禁用，不能拉取新数据。",
        "configuration",
        "如需补齐或刷新数据，请先启用固定数据源；已有标准数据仍可直接读取。",
        False,
    ),
    "source_control_unavailable": ErrorDefinition(
        "外部数据源管理暂时不可用",
        "外部数据源配置或健康检查服务当前不可用。",
        "service",
        "请检查数据平台 API 和连接器运行环境后重试。",
        True,
    ),
    "fixed_data_invalid": ErrorDefinition(
        "固定数据无法读取",
        "固定版本或其上游、分区缺失或损坏。",
        "data_quality",
        "请联系管理员恢复该数据版本，再刷新或重新查询。原引用需要对应同一版本。",
        False,
    ),
    "access_conflict": ErrorDefinition(
        "数据访问发生冲突",
        "数据版本或访问证据已经变化。",
        "conflict",
        "请刷新当前数据版本后重试。",
        False,
    ),
    "release_conflict": ErrorDefinition(
        "数据版本发生冲突",
        "数据版本已被其他操作更新。",
        "conflict",
        "请刷新当前版本并重新确认。",
        False,
    ),
    "fitness_blocked": ErrorDefinition(
        "数据用途校验未通过",
        "当前数据不满足所选用途的使用条件。",
        "data_quality",
        "请查看未通过的检查项，补齐数据或调整用途。",
        False,
    ),
    "invalid_cursor": ErrorDefinition(
        "分页位置已失效",
        "当前分页位置无法继续使用。",
        "validation",
        "请返回第一页重新查询。",
        False,
    ),
}


_SOURCE_DEFINITIONS: Final[dict[str, ErrorDefinition]] = {
    "connector_definition_missing": ErrorDefinition(
        "连接器定义未加载",
        "当前连接器没有可用的运行定义。",
        "configuration",
        "请检查连接器注册和 API 服务启动日志后重试。",
        False,
    ),
    "credential_invalid": ErrorDefinition(
        "外部数据源凭证无效",
        "外部服务拒绝了当前凭证。",
        "authentication",
        "请重新填写凭证，并确认凭证已启用且尚未失效。",
        False,
    ),
    "credential_unavailable": ErrorDefinition(
        "外部数据源凭证不可用",
        "没有找到当前连接所需的可用凭证。",
        "authentication",
        "请重新填写并保存连接凭证后再次测试。",
        False,
    ),
    "tushare_code_40101": ErrorDefinition(
        "TuShare Token 无效",
        "TuShare 拒绝了当前 Token。",
        "authentication",
        "请重新填写 Token，并确认没有多余空格、Token 已启用且尚未失效。",
        False,
    ),
    "tushare_code_2002": ErrorDefinition(
        "TuShare 接口权限不足",
        "当前 TuShare 账号没有测试接口的访问权限。",
        "authorization",
        "请登录 TuShare 查看账号积分和接口权限，或改用具备权限的 Token。",
        False,
    ),
    "sdk_unavailable": ErrorDefinition(
        "AKShare 运行库不可用",
        "API 运行环境无法加载 AKShare。",
        "configuration",
        "请确认 API 环境已安装受支持的 AKShare 版本并重启服务。",
        False,
    ),
    "sdk_version_changed": ErrorDefinition(
        "AKShare 版本不兼容",
        "当前 AKShare 版本与平台适配版本不一致。",
        "configuration",
        "请安装平台支持的 AKShare 版本，或完成新版接口适配后再测试。",
        False,
    ),
    "sdk_api_missing": ErrorDefinition(
        "AKShare 接口不存在",
        "当前 AKShare 包中没有连接测试所需的接口。",
        "configuration",
        "请检查 AKShare 版本和本地 API 目录后重试。",
        False,
    ),
    "sdk_fallback_api_missing": ErrorDefinition(
        "AKShare 备用接口不存在",
        "当前 AKShare 包中没有可用的备用行情接口。",
        "configuration",
        "请升级或重新安装平台支持的 AKShare 版本。",
        False,
    ),
    "sdk_fallback_symbol_unsupported": ErrorDefinition(
        "备用接口不支持该证券",
        "AKShare 备用行情入口暂不支持当前证券代码。",
        "configuration",
        "请稍后重试主入口，或改用支持该市场的数据源。",
        False,
    ),
    "sdk_request_failed": ErrorDefinition(
        "AKShare 请求失败",
        "AKShare 未能从上游服务读取测试数据。",
        "upstream",
        "请确认 API 服务可以访问外网，并检查上游服务状态后重试。",
        True,
    ),
    "sdk_primary_and_fallback_failed": ErrorDefinition(
        "AKShare 主备用接口均不可用",
        "AKShare 的主行情和备用行情入口均未返回可用数据。",
        "upstream",
        "请检查 API 服务的外网、代理和 DNS 配置，并在上游恢复后重试。",
        True,
    ),
    "transport_timeout": ErrorDefinition(
        "外部数据读取超时",
        "在限定时间内没有收到外部数据服务响应。",
        "timeout",
        "请检查网络状态，并适当增加连接超时时间后重试。",
        True,
    ),
    "http_transport_failed": ErrorDefinition(
        "外部数据服务无法访问",
        "API 服务无法连接 TuShare。",
        "network",
        "请检查外网、代理、DNS 和防火墙设置后重试。",
        True,
    ),
    "probe_execution_failed": ErrorDefinition(
        "连接测试执行失败",
        "平台执行连接测试时发生异常。",
        "internal",
        "请查看安全诊断详情和 API 日志，修复运行环境后重试。",
        True,
    ),
    "probe_response_invalid": ErrorDefinition(
        "连接测试结果无效",
        "连接器返回了平台无法识别的测试结果。",
        "internal",
        "请检查连接器实现和版本后重试。",
        False,
    ),
    "response_schema_hash_mismatch": ErrorDefinition(
        "外部数据结构发生变化",
        "返回字段与当前连接器定义不一致。",
        "schema_drift",
        "请检查来源包或外部 API 是否升级，完成字段适配后再使用相关数据。",
        False,
    ),
    "daily_schema_changed": ErrorDefinition(
        "TuShare 日线结构发生变化",
        "TuShare 日线数据字段与当前适配不一致。",
        "schema_drift",
        "请核对 TuShare 文档和来源包版本，完成字段适配后再测试。",
        False,
    ),
    "hist_schema_changed": ErrorDefinition(
        "AKShare 历史行情结构发生变化",
        "AKShare 历史行情字段与当前适配不一致。",
        "schema_drift",
        "请核对 AKShare 文档和包版本，完成字段适配后再测试。",
        False,
    ),
    "sdk_fallback_payload_changed": ErrorDefinition(
        "备用行情返回格式发生变化",
        "AKShare 备用行情返回值无法按当前格式解析。",
        "schema_drift",
        "请检查 AKShare 版本和原始响应结构，完成适配后再测试。",
        False,
    ),
    "sdk_fallback_schema_changed": ErrorDefinition(
        "备用行情数据结构发生变化",
        "AKShare 备用行情字段与当前适配不一致。",
        "schema_drift",
        "请检查 AKShare 版本和原始字段，完成适配后再测试。",
        False,
    ),
}


_SECRET_NAME_PATTERN = re.compile(
    r"(?i)(authorization|cookie|credential|password|secret|token|api[_-]?key)"
)
_SECRET_VALUE_PATTERN = re.compile(
    r"(?i)(authorization|cookie|credential|password|secret|token|api[_-]?key)"
    r"(\s*[:=]\s*)([^\s,;；]+)"
)


def build_api_error(
    code: str,
    *,
    message: str | None = None,
    category: str | None = None,
    suggestion: str | None = None,
    retryable: bool | None = None,
    diagnostics: Mapping[str, object] | None = None,
    request_id: str | None = None,
) -> ApiErrorDetail:
    definition = _SOURCE_DEFINITIONS.get(code) or _DEFAULT_DEFINITIONS.get(code)
    if definition is None:
        definition = _definition_for_category(category)
    return ApiErrorDetail(
        code=code,
        title=definition.title,
        message=sanitize_error_text(message or definition.message),
        category=category or definition.category,
        suggestion=sanitize_error_text(suggestion or definition.suggestion),
        retryable=definition.retryable if retryable is None else retryable,
        diagnostics=sanitize_diagnostics(diagnostics or {}),
        request_id=request_id,
    )


def exception_diagnostics(error: BaseException) -> dict[str, object]:
    return sanitize_diagnostics(
        {
            "original_error_type": type(error).__name__,
            "original_error_message": str(error),
        }
    )


def sanitize_diagnostics(value: Mapping[str, object]) -> dict[str, object]:
    return {str(key): _sanitize_value(str(key), item) for key, item in value.items()}


def sanitize_error_text(value: str) -> str:
    sanitized = _sanitize_value("message", value)
    return sanitized if isinstance(sanitized, str) else str(sanitized)


def _sanitize_value(name: str, value: object) -> object:
    if _SECRET_NAME_PATTERN.search(name):
        return "<已隐藏>"
    if isinstance(value, str):
        return _SECRET_VALUE_PATTERN.sub(r"\1\2<已隐藏>", value)[:2_000]
    if isinstance(value, Mapping):
        return sanitize_diagnostics({str(key): item for key, item in value.items()})
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [_sanitize_value(name, item) for item in value[:50]]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:2_000]


def _definition_for_category(category: str | None) -> ErrorDefinition:
    definitions = {
        "authentication": ErrorDefinition(
            "外部数据源凭证不可用",
            "外部服务无法使用当前凭证。",
            "authentication",
            "请检查并重新填写凭证后重试。",
            False,
        ),
        "authorization": _DEFAULT_DEFINITIONS["permission_denied"],
        "configuration": ErrorDefinition(
            "连接配置不正确",
            "当前连接参数无法用于访问外部数据服务。",
            "configuration",
            "请检查连接参数和来源包配置后重试。",
            False,
        ),
        "quota_exhausted": ErrorDefinition(
            "外部接口额度已用完",
            "当前账号的外部接口额度不足。",
            "quota_exhausted",
            "请等待额度恢复、升级账号权限或降低调用频率。",
            True,
        ),
        "rate_limited": ErrorDefinition(
            "外部接口请求过于频繁",
            "外部服务暂时限制了当前请求。",
            "rate_limited",
            "请等待限制解除后重试，并降低调用频率。",
            True,
        ),
        "schema_drift": _SOURCE_DEFINITIONS["response_schema_hash_mismatch"],
        "timeout": _SOURCE_DEFINITIONS["transport_timeout"],
        "network": _SOURCE_DEFINITIONS["http_transport_failed"],
        "upstream": _DEFAULT_DEFINITIONS["source_unavailable"],
    }
    return definitions.get(category or "", _DEFAULT_DEFINITIONS["request_failed"])


__all__ = (
    "ApiErrorDetail",
    "build_api_error",
    "exception_diagnostics",
    "sanitize_diagnostics",
    "sanitize_error_text",
)
