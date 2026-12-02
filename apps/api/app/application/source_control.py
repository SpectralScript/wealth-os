"""WealthOS 来源控制面应用服务。

该模块只管理平台配置与运行状态投影。健康检查委托给连接器对应的执行入口，来源
数据、分区、Snapshot 或质量事实均不在控制面写入 WealthOS 数据库。
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.application.managed_source_catalog import FUTU_CONNECTOR, MANAGED_SOURCE_CONNECTORS
from app.application.quant_gateway import (
    QuantCompatibilityReport,
    QuantGateway,
    QuantGatewayError,
    QuantSourceCapability,
    QuantSourceProbeRequest,
    QuantSourceProbeResult,
)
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
from app.application.source_credentials import (
    CredentialResolutionError,
    SourceCredentialProtector,
    SourceCredentialRef,
    SourceCredentialResolver,
)
from app.application.standard_data_catalog import (
    STANDARD_DATA_SOURCE_REFERENCES_BY_API,
    STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API,
)
from app.core.api_errors import build_api_error
from app.core.time import now_china
from app.models.source_control import (
    SourceControlAuditEvent,
    SourceControlConnection,
    SourceControlHealthObservation,
)

_VIEW_ROLES = frozenset({"viewer", "researcher", "operator", "trader", "admin"})
_WRITE_ROLES = frozenset({"operator", "admin"})
_ADMIN_ROLES = frozenset({"admin"})
_ENVIRONMENTS = frozenset({"development", "test", "staging", "production"})
_HEALTH_STATUSES = frozenset({"healthy", "degraded", "unhealthy", "unknown"})
_AKSHARE_PUBLIC_REFERENCE = "vault://public/akshare"


class SourceControlConflictError(RuntimeError):
    """来源控制配置发生乐观并发或稳定身份冲突。"""


class SourceControlService:
    """独立来源控制面；数据库事实与量化数据面没有外键或仓储耦合。"""

    def __init__(
        self,
        sessions: Callable[[], Session],
        *,
        quant_gateway: QuantGateway,
        credential_protector: SourceCredentialProtector | None,
        credential_resolver: SourceCredentialResolver,
        clock: Callable[[], datetime] = now_china,
        futu_probe: Callable[[Mapping[str, str]], QuantSourceProbeResult] | None = None,
        futu_credentials: Callable[[Mapping[str, str]], Mapping[str, str]] | None = None,
    ) -> None:
        self._sessions = sessions
        self._quant = quant_gateway
        self._protector = credential_protector
        self._resolver = credential_resolver
        self._clock = clock
        self._futu_probe = futu_probe
        self._futu_credentials = futu_credentials

    def list_source_connectors(self, principal: CatalogPrincipal) -> tuple[dict[str, Any], ...]:
        self._require(principal, _VIEW_ROLES, "查看来源连接器")
        report = self._compatibility()
        try:
            capabilities = self._source_capabilities()
        except QuantGatewayError as error:
            raise CatalogServiceUnavailableError(
                "来源能力目录不可用，请核对源码环境后刷新。"
            ) from error
        with self._sessions() as session:
            sources = {
                row.connector_code: row
                for row in session.scalars(sa.select(SourceControlConnection))
            }
        return tuple(
            _connector_read(
                item, report.package_version, principal, sources.get(item.connector_code)
            )
            for item in capabilities
        )

    def get_source_connector_apis(
        self,
        connector_code: str,
        connector_revision: int,
        principal: CatalogPrincipal,
    ) -> dict[str, Any]:
        self._require(principal, _VIEW_ROLES, "查看来源能力目录")
        connector = self._connector(connector_code, connector_revision, principal)
        try:
            capability = next(
                item
                for item in self._source_capabilities()
                if item.connector_code == connector_code
            )
        except (QuantGatewayError, StopIteration) as error:
            raise CatalogServiceUnavailableError(
                "来源公共能力目录不可用，请刷新后重试。"
            ) from error
        return {
            "connector_code": connector_code,
            "connector_revision": connector_revision,
            "package_name": connector["package_name"],
            "package_version": connector["connector_version"],
            "access_mode": connector["access_mode"],
            "package_documentation_url": connector["package_documentation_url"],
            "source_identity": capability.source_identity,
            "groups": _capability_groups(capability),
        }

    def list_sources(
        self,
        filters: SourceCatalogFilter,
        page: CatalogPageRequest,
        principal: CatalogPrincipal,
    ) -> dict[str, object]:
        self._require(principal, _VIEW_ROLES, "查看数据来源")
        if filters.environment is not None and filters.environment not in _ENVIRONMENTS:
            raise CatalogValidationError("environment 筛选值无效。")
        if filters.health_status is not None and filters.health_status not in _HEALTH_STATUSES:
            raise CatalogValidationError("health_status 筛选值无效。")
        with self._sessions() as session:
            rows = tuple(
                session.scalars(
                    sa.select(SourceControlConnection).order_by(
                        SourceControlConnection.connector_code
                    )
                )
            )
        search = None if filters.search is None else filters.search.strip().lower()
        filtered = tuple(
            item
            for item in rows
            if (filters.connector_code is None or item.connector_code == filters.connector_code)
            and (filters.environment is None or item.environment == filters.environment)
            and (filters.health_status is None or item.health_status == filters.health_status)
            and (
                not search
                or search in f"{item.source_key} {item.name} {item.connector_code}".lower()
            )
        )
        offset = _decode_cursor(page.cursor)
        if offset > len(filtered):
            raise CatalogCursorError("来源目录分页位置已经失效。")
        selected = filtered[offset : offset + page.limit]
        next_offset = offset + len(selected)
        return {
            "items": tuple(self._source_projection(item, principal) for item in selected),
            "total": len(filtered),
            "next_cursor": (_encode_cursor(next_offset) if next_offset < len(filtered) else None),
        }

    def get_source(self, source_id: str, principal: CatalogPrincipal) -> dict[str, object]:
        self._require(principal, _VIEW_ROLES, "查看数据来源")
        with self._sessions() as session:
            source = session.get(SourceControlConnection, source_id)
            if source is None:
                raise CatalogNotFoundError("DataSource 不存在。")
            return self._source_projection(source, principal)

    def configure_source(
        self,
        connector_code: str,
        request: ConfigureSourceRequest,
        principal: CatalogPrincipal,
    ) -> dict[str, object]:
        self._require(principal, _ADMIN_ROLES, "配置数据来源")
        self._connector(connector_code, request.connector_revision, principal)
        _validate_configuration(connector_code, request)
        with self._sessions() as session:
            source = session.scalar(
                sa.select(SourceControlConnection).where(
                    SourceControlConnection.connector_code == connector_code
                )
            )
            is_new = source is None
            changed_fields: tuple[str, ...]
            if source is None:
                if request.expected_lock_version is not None:
                    raise CatalogValidationError("首次配置不能提供 lock_version。")
                credential_ref = self._credential_ref(connector_code, request)
                source = SourceControlConnection(
                    connector_code=connector_code,
                    connector_revision=request.connector_revision,
                    source_key=connector_code,
                    name=request.name.strip(),
                    environment=request.environment,
                    credential_ref=credential_ref,
                    config=dict(request.config),
                    enabled=request.enabled,
                    health_status="unknown",
                    health_check_interval_seconds=request.health_check_interval_seconds,
                    quota_policy=dict(request.quota_policy),
                    compliance_policy=dict(request.compliance_policy),
                    created_by=principal.subject,
                    updated_by=principal.subject,
                )
                session.add(source)
                session.flush()
                changed_fields = (
                    "name",
                    "environment",
                    "credential_ref",
                    "config",
                    "enabled",
                    "health_check_interval_seconds",
                    "quota_policy",
                    "compliance_policy",
                )
                credential_changed = connector_code not in _PUBLIC_CONNECTORS
            else:
                if request.expected_lock_version != source.lock_version:
                    raise SourceControlConflictError("Source lock_version 已过期。")
                if source.connector_revision != request.connector_revision:
                    raise SourceControlConflictError("不能原地切换来源能力修订。")
                values: dict[str, object] = {
                    "name": request.name.strip(),
                    "environment": request.environment,
                    "config": dict(request.config),
                    "enabled": request.enabled,
                    "health_check_interval_seconds": request.health_check_interval_seconds,
                    "quota_policy": dict(request.quota_policy),
                    "compliance_policy": dict(request.compliance_policy),
                }
                credential_changed = connector_code not in _PUBLIC_CONNECTORS and (
                    request.credential_ref is not None or request.credentials is not None
                )
                if credential_changed:
                    values["credential_ref"] = self._credential_ref(connector_code, request)
                changed_fields = tuple(
                    key for key, value in values.items() if getattr(source, key) != value
                )
                for key, value in values.items():
                    setattr(source, key, value)
                source.updated_by = principal.subject
                source.lock_version += 1
            session.add(
                SourceControlAuditEvent(
                    source_id=source.id,
                    action="configured" if is_new else "reconfigured",
                    changed_fields=list(changed_fields),
                    credential_binding_changed=credential_changed,
                    actor=principal.subject,
                    occurred_at=self._clock(),
                )
            )
            session.commit()
            session.refresh(source)
            return self._source_projection(source, principal)

    def set_source_enabled(
        self,
        source_id: str,
        request: SetSourceEnabledRequest,
        principal: CatalogPrincipal,
    ) -> dict[str, object]:
        self._require(principal, _WRITE_ROLES, "启用或禁用数据来源")
        with self._sessions() as session:
            source = session.get(SourceControlConnection, source_id)
            if source is None:
                raise CatalogNotFoundError("DataSource 不存在。")
            if source.lock_version != request.expected_lock_version:
                raise SourceControlConflictError("Source lock_version 已过期。")
            source.enabled = request.enabled
            source.updated_by = principal.subject
            source.lock_version += 1
            session.add(
                SourceControlAuditEvent(
                    source_id=source.id,
                    action="enabled" if request.enabled else "disabled",
                    changed_fields=["enabled"],
                    credential_binding_changed=False,
                    actor=principal.subject,
                    occurred_at=self._clock(),
                )
            )
            session.commit()
            session.refresh(source)
            return self._source_projection(source, principal)

    def test_source_connection(
        self,
        request: SourceConnectionTestRequest,
        principal: CatalogPrincipal,
    ) -> dict[str, object]:
        self._require(
            principal,
            _ADMIN_ROLES
            if request.source_id is None
            or (
                request.connector_code == FUTU_CONNECTOR
                and (request.credentials is not None or request.credential_ref is not None)
            )
            else _WRITE_ROLES,
            "测试数据来源连接",
        )
        self._connector(request.connector_code, request.connector_revision, principal)
        self._require_probe(request.connector_code, request.connector_revision, principal)
        credentials = self._resolve_test_credentials(request)
        result = self._probe(request.connector_code, credentials)
        return {
            "connector_code": request.connector_code,
            "connector_revision": request.connector_revision,
            "results": (_connection_test_item(result),),
        }

    def run_source_health_check(
        self,
        source_id: str,
        principal: CatalogPrincipal,
    ) -> dict[str, object]:
        self._require(principal, _WRITE_ROLES, "执行来源健康检查")
        with self._sessions() as session:
            source = session.get(SourceControlConnection, source_id)
            if source is None:
                raise CatalogNotFoundError("DataSource 不存在。")
            if not source.enabled:
                raise CatalogValidationError("已禁用的数据源不能执行健康检查。")
            if source.connector_code == FUTU_CONNECTOR and (
                source.quota_policy or source.compliance_policy
            ):
                raise CatalogValidationError("富途来源的配额或合规规则尚未接入执行。")
            self._require_probe(source.connector_code, source.connector_revision, principal)
            credentials = self._resolve_credentials(source.connector_code, source.credential_ref)
            result = self._probe(source.connector_code, credentials)
            checked_at = self._clock()
            observation = SourceControlHealthObservation(
                source_id=source.id,
                capability_code=result.capability_code,
                kind=result.kind,
                status=result.status,
                latency_ms=result.latency_ms,
                error_category=result.error_category,
                error_code=result.error_code,
                checked_at=checked_at,
            )
            session.add(observation)
            source.health_status = result.status
            source.last_checked_at = checked_at
            session.commit()
            session.refresh(observation)
            return {
                "source_id": source.id,
                "results": (_health_read(observation, result.capability_code),),
            }

    def probe_due(self, *, limit: int = 100) -> int:
        """按平台控制策略调度各连接器的健康检查。"""

        if not 1 <= limit <= 1000:
            raise ValueError("limit 必须在 1 到 1000 之间。")
        now = self._clock()
        with self._sessions() as session:
            sources = tuple(
                session.scalars(
                    sa.select(SourceControlConnection)
                    .where(SourceControlConnection.enabled.is_(True))
                    .order_by(SourceControlConnection.connector_code)
                )
            )
            due_ids = tuple(
                source.id
                for source in sources
                if _is_due(
                    source.last_checked_at,
                    now=now,
                    interval_seconds=source.health_check_interval_seconds,
                )
            )[:limit]
        principal = CatalogPrincipal(
            subject="worker:source-control-health",
            roles=frozenset({"operator"}),
        )
        checked = 0
        for source_id in due_ids:
            try:
                self.run_source_health_check(source_id, principal)
            except (
                CatalogNotFoundError,
                CatalogServiceUnavailableError,
                CatalogValidationError,
            ):
                continue
            checked += 1
        return checked

    def _connector(self, code: str, revision: int, principal: CatalogPrincipal) -> dict[str, Any]:
        connectors = {item["code"]: item for item in self.list_source_connectors(principal)}
        connector = connectors.get(code)
        if connector is None or connector["revision"] != revision:
            raise CatalogNotFoundError("SourceConnector 不存在。")
        return connector

    def _require_probe(self, code: str, revision: int, principal: CatalogPrincipal) -> None:
        connector = self._connector(code, revision, principal)
        if not connector["capability_schema"].get("probe_supported"):
            raise CatalogServiceUnavailableError(
                "当前仅接通来源能力目录，在线连接测试将在受控来源执行轮次接入。"
            )

    def _source_projection(
        self, source: SourceControlConnection, principal: CatalogPrincipal
    ) -> dict[str, object]:
        try:
            connector = self._connector(source.connector_code, source.connector_revision, principal)
            probe_supported = bool(connector["capability_schema"].get("probe_supported"))
        except (CatalogServiceUnavailableError, CatalogNotFoundError):
            # 库环境失效不能掩盖已保存的控制事实，也不能阻止撤销来源授权。
            probe_supported = False
        return _source_catalog(
            source,
            principal,
            probe_supported=probe_supported,
        )

    def _source_capabilities(self) -> tuple[QuantSourceCapability, ...]:
        installed = self._quant.describe_sources()
        platform = tuple(
            QuantSourceCapability(
                connector_code=code,
                dependency_installed=True,
                dependency_version="v1",
                data_types=(),
                native_methods=tuple(
                    api
                    for connector, api in STANDARD_DATA_SOURCE_REFERENCES_BY_API
                    if connector == code
                ),
                source_identity=f"wealth-os:{code}/v1",
                probe_supported=code == FUTU_CONNECTOR and self._futu_probe is not None,
            )
            for code in MANAGED_SOURCE_CONNECTORS
        )
        return (*installed, *platform)

    def _compatibility(self) -> QuantCompatibilityReport:
        try:
            report = self._quant.compatibility()
        except QuantGatewayError as error:
            raise CatalogServiceUnavailableError("WealthQuant 来源能力不可用。") from error
        if not report.compatible:
            raise CatalogServiceUnavailableError("WealthQuant 与 WealthOS 不兼容。")
        return report

    def _credential_ref(self, code: str, request: ConfigureSourceRequest) -> str:
        if code in _PUBLIC_CONNECTORS:
            return _AKSHARE_PUBLIC_REFERENCE if code == "akshare" else f"public://{code}"
        if request.credentials is not None and request.credential_ref is not None:
            raise CatalogValidationError("不能同时提交 Token 和凭证引用。")
        if request.credentials is not None:
            _validate_credentials(code, request.credentials)
            if self._protector is None:
                raise CatalogServiceUnavailableError("来源凭证加密服务尚未配置。")
            credentials = request.credentials
            if code == FUTU_CONNECTOR:
                if self._futu_credentials is None:
                    raise CatalogServiceUnavailableError("富途凭证校验尚未配置。")
                credentials = self._futu_credentials(credentials)
            return self._protector.protect(credentials).value
        if request.credential_ref is not None:
            return SourceCredentialRef(request.credential_ref).value
        raise CatalogValidationError(
            "首次配置富途时必须提供 AppKey ID 和 Ed25519 私钥。"
            if code == FUTU_CONNECTOR
            else "首次配置 TuShare 时必须提供 Token。"
        )

    def _resolve_test_credentials(self, request: SourceConnectionTestRequest) -> Mapping[str, str]:
        if request.credentials is not None:
            _validate_credentials(request.connector_code, request.credentials)
            return MappingProxyType(dict(request.credentials))
        credential_ref = request.credential_ref
        if credential_ref is None and request.source_id is not None:
            with self._sessions() as session:
                source = session.get(SourceControlConnection, request.source_id)
                if source is None:
                    raise CatalogNotFoundError("DataSource 不存在。")
                if source.connector_code != request.connector_code:
                    raise CatalogValidationError("数据源与待测试连接器不匹配。")
                credential_ref = source.credential_ref
        if request.connector_code in _PUBLIC_CONNECTORS:
            return MappingProxyType({})
        if credential_ref is None:
            raise CatalogValidationError(
                "测试富途连接时必须提供 AppKey ID 和 Ed25519 私钥。"
                if request.connector_code == FUTU_CONNECTOR
                else "测试 TuShare 时必须提供 Token。"
            )
        return self._resolve_credentials(request.connector_code, credential_ref)

    def _resolve_credentials(self, code: str, credential_ref: str) -> Mapping[str, str]:
        if code in _PUBLIC_CONNECTORS:
            return MappingProxyType({})
        try:
            values = self._resolver.resolve(SourceCredentialRef(credential_ref))
            return MappingProxyType({key: values.require(key) for key in values.keys})
        except CredentialResolutionError as error:
            raise CatalogValidationError("已保存的来源凭证不可用。") from error

    def _probe(self, code: str, credentials: Mapping[str, str]) -> QuantSourceProbeResult:
        if code == FUTU_CONNECTOR:
            if self._futu_probe is None:
                raise CatalogServiceUnavailableError("富途连接探测尚未配置。")
            return self._futu_probe(credentials)
        try:
            return self._quant.probe_source(
                QuantSourceProbeRequest(connector_code=code, credentials=credentials)
            )
        except QuantGatewayError as error:
            raise CatalogServiceUnavailableError("WealthQuant 来源探测不可用。") from error

    @staticmethod
    def _require(principal: CatalogPrincipal, roles: frozenset[str], action: str) -> None:
        if not principal.roles & roles:
            raise CatalogPermissionDeniedError(f"当前主体无权{action}。")


_CONNECTORS: dict[str, dict[str, Any]] = {
    "akshare": {
        "package_name": "AKShare",
        "documentation_url": "https://akshare.akfamily.xyz/data/index.html",
        "credential_fields": (),
    },
    "tushare": {
        "package_name": "TuShare",
        "documentation_url": "https://tushare.pro/document/2",
        "credential_fields": ("access_token",),
    },
    **{
        code: {
            "package_name": item.name,
            "documentation_url": item.documentation_url or None,
            "credential_fields": item.credential_fields,
        }
        for code, item in MANAGED_SOURCE_CONNECTORS.items()
    },
}
_PUBLIC_CONNECTORS = {
    "akshare",
    *(code for code, item in MANAGED_SOURCE_CONNECTORS.items() if not item.credential_fields),
}


def _native_names(capability: QuantSourceCapability) -> tuple[str, ...]:
    return tuple(
        sorted(
            set(capability.native_methods)
            | {
                api
                for connector, api in STANDARD_DATA_SOURCE_REFERENCES_BY_API
                if connector == capability.connector_code
            }
        )
    )


def _connector_read(
    capability: QuantSourceCapability,
    wealth_quant_version: str,
    principal: CatalogPrincipal,
    source: SourceControlConnection | None,
) -> dict[str, Any]:
    code = capability.connector_code
    definition = _CONNECTORS[code]
    platform_source = MANAGED_SOURCE_CONNECTORS.get(code)
    access_mode = "wealth_quant_adapter"
    if platform_source:
        access_mode = (
            "registered_file"
            if platform_source.imported
            else "managed_authenticated_observation"
            if platform_source.credential_fields
            else "managed_public_observation"
        )
    package_version = capability.dependency_version or "未安装或未提供版本"
    native_count = len(_native_names(capability))
    standard_codes = {
        ref.item_code
        for (connector, _), references in STANDARD_DATA_SOURCE_REFERENCES_BY_API.items()
        if connector == code
        for ref in references
    }
    configuration_state = (
        "not_configured" if source is None else "configured" if source.enabled else "disabled"
    )
    if not capability.dependency_installed:
        reason, message = (
            "dependency_missing",
            "缺少来源可选依赖，请由管理员同步该环境对应的 WealthQuant extra。",
        )
    elif source is None:
        reason, message = (
            "not_configured",
            "此来源无需凭证。保存配置并启用后可按标准数据定义使用。"
            if code in _PUBLIC_CONNECTORS
            else "尚未配置来源；当前只展示库公开能力，不代表账号已获授权。",
        )
    elif not source.enabled:
        reason, message = "disabled", "来源配置已保存但未启用；目录仍可浏览。"
    elif source.health_status in {"unhealthy", "degraded"}:
        reason, message = (
            "source_failed",
            "最近来源检查存在异常；旧健康记录不代表当前在线可用，请按失败原因处理。",
        )
    elif platform_source and (source.quota_policy or source.compliance_policy):
        reason, message = "not_integrated", "来源当前的配额或合规规则尚未接入执行。"
    elif platform_source:
        reason, message = "available", "已启用。使用范围见对应标准数据。"
    elif not capability.probe_supported:
        reason, message = (
            "not_integrated",
            "已启用 AKShare 配置。当前可浏览公开接口目录，在线测试与采集尚未接通。"
            if code == "akshare"
            else "在线测试与采集尚未接通。可在标准数据页查看已接入的有限归档准备。",
        )
    else:
        reason, message = "available", "可按权限执行连接测试；测试成功不表示历史数据已经准备。"
    return {
        "code": code,
        "revision": 1,
        "package_name": definition["package_name"],
        "access_mode": access_mode,
        "package_documentation_url": definition["documentation_url"],
        "connector_version": package_version,
        "version_label": f"{definition['package_name']} {package_version}",
        "version_source": capability.source_identity
        if code in MANAGED_SOURCE_CONNECTORS
        else f"wealth-quant:{wealth_quant_version}",
        "lifecycle_status": "active",
        "capability_schema": {
            "authority": "wealth_os" if code in MANAGED_SOURCE_CONNECTORS else "wealth_quant",
            "catalog_schema": "wealth-os.source-capabilities/v1",
            "source_identity": capability.source_identity,
            "standard_data_count": len(standard_codes),
            "native_method_count": native_count,
            "probe_supported": capability.probe_supported,
        },
        "availability": {
            "code": reason,
            "message": message,
            "dependency_installed": capability.dependency_installed,
            "configuration_state": configuration_state,
            "execution_admitted": capability.probe_supported
            or (platform_source is not None and reason == "available"),
            "health_status": "unknown" if source is None else source.health_status,
        },
        "config_schema": {
            "type": "object",
            "properties": (
                {}
                if code in MANAGED_SOURCE_CONNECTORS
                else {"timeout_seconds": {"type": "number", "minimum": 1, "maximum": 120}}
            ),
            "additionalProperties": False,
        },
        "credential_field_names": definition["credential_fields"],
        "streams": (),
        "api_count": len(capability.data_types) + native_count,
        "allowed_actions": ("view", "configure") if principal.roles & _ADMIN_ROLES else ("view",),
    }


def _capability_groups(capability: QuantSourceCapability) -> tuple[dict[str, Any], ...]:
    groups: list[dict[str, Any]] = []
    if capability.data_types:
        groups.append(
            {
                "code": "standard",
                "title": "标准数据定义",
                "documentation_url": None,
                "apis": tuple(
                    {
                        "api_name": item.name,
                        "display_name": item.name,
                        "description": "库标准数据定义；固定版本浏览与有限归档准备见标准数据页。",
                        "documentation_url": None,
                        "category_path": ("标准数据",),
                        "parameters": (),
                        "referenced_by": (),
                        "source_replica_asset_keys": (),
                        "schema_hash": item.schema_hash,
                        "history_mode": item.history_mode,
                        "data_fields": tuple(
                            {
                                "name": field.name,
                                "type": field.type,
                                "nullable": field.nullable,
                                "unit": field.unit,
                            }
                            for field in item.fields
                        ),
                    }
                    for item in capability.data_types
                ),
            }
        )
    native_names = _native_names(capability)
    if native_names:
        references_by_api = STANDARD_DATA_SOURCE_REFERENCES_BY_API
        asset_keys_by_api = STANDARD_DATA_SOURCE_REPLICA_ASSET_KEYS_BY_API
        groups.append(
            {
                "code": "raw",
                "title": "原始只读接口",
                "documentation_url": None,
                "apis": tuple(
                    {
                        "api_name": "raw." + name,
                        "display_name": name,
                        "description": (
                            "按关联标准数据的授权与字段口径读取。"
                            if (capability.connector_code, name) in references_by_api
                            else "来源公开能力，业务读取前须登记标准数据。"
                        ),
                        "documentation_url": None,
                        "category_path": ("原始接口",),
                        "parameters": (),
                        "referenced_by": tuple(
                            {"item_code": ref.item_code, "item_name": ref.item_name}
                            for ref in references_by_api.get((capability.connector_code, name), ())
                        ),
                        "source_replica_asset_keys": asset_keys_by_api.get(
                            (capability.connector_code, name), ()
                        ),
                        "data_fields": (),
                        "schema_hash": None,
                        "history_mode": None,
                    }
                    for name in native_names
                ),
            }
        )
    return tuple(groups)


def _source_read(source: SourceControlConnection) -> dict[str, object]:
    return {
        "id": source.id,
        "connector_code": source.connector_code,
        "connector_revision": source.connector_revision,
        "source_key": source.source_key,
        "name": source.name,
        "environment": source.environment,
        "credential_configured": source.connector_code not in _PUBLIC_CONNECTORS
        and bool(source.credential_ref),
        "config": dict(source.config),
        "health_status": source.health_status,
        "last_checked_at": source.last_checked_at,
        "health_check_interval_seconds": source.health_check_interval_seconds,
        "quota_policy": dict(source.quota_policy),
        "compliance_policy": dict(source.compliance_policy),
        "enabled": source.enabled,
        "created_by": source.created_by,
        "updated_by": source.updated_by,
        "lock_version": source.lock_version,
    }


def _source_catalog(
    source: SourceControlConnection,
    principal: CatalogPrincipal,
    *,
    probe_supported: bool = False,
) -> dict[str, object]:
    actions = ["view"]
    if principal.roles & _WRITE_ROLES:
        actions.append("disable" if source.enabled else "enable")
        if source.enabled and probe_supported:
            actions.append("health_check")
    if principal.roles & _ADMIN_ROLES:
        actions.append("configure")
    return {"source": _source_read(source), "allowed_actions": tuple(actions)}


def _validate_configuration(code: str, request: ConfigureSourceRequest) -> None:
    if request.environment not in _ENVIRONMENTS:
        raise CatalogValidationError("environment 无效。")
    if not request.name.strip():
        raise CatalogValidationError("来源配置名称不能为空。")
    allowed_config = set() if code in MANAGED_SOURCE_CONNECTORS else {"timeout_seconds"}
    if set(request.config) - allowed_config:
        raise CatalogValidationError("此来源不支持所提交的配置字段。")
    timeout = request.config.get("timeout_seconds", 30)
    if (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or not 1 <= timeout <= 120
    ):
        raise CatalogValidationError("timeout_seconds 必须在 1 到 120 之间。")
    if code in _PUBLIC_CONNECTORS:
        # 兼容已发布客户端提交的公开占位引用，禁止给公开连接器绑定实际凭证。
        if request.credentials is not None or request.credential_ref not in (
            None,
            _AKSHARE_PUBLIC_REFERENCE,
        ):
            raise CatalogValidationError("此来源无需凭证，请移除 Token 或私有凭证引用。")
    elif request.credentials is not None:
        _validate_credentials(code, request.credentials)


def _validate_credentials(code: str, credentials: Mapping[str, str]) -> None:
    expected = set(_CONNECTORS[code]["credential_fields"])
    if set(credentials) != expected or any(not value for value in credentials.values()):
        raise CatalogValidationError(
            "请同时提交富途 AppKey ID 和 Ed25519 私钥。"
            if code == FUTU_CONNECTOR
            else "Token 不符合 WealthQuant 来源能力要求。"
        )


def _probe_diagnostics(capability_code: str) -> dict[str, str]:
    is_futu = capability_code.startswith(f"data.source.{FUTU_CONNECTOR}.")
    authority = "wealth_os" if is_futu else "wealth_quant"
    return {"authority": authority, "capability_code": capability_code}


def _connection_test_item(result: QuantSourceProbeResult) -> dict[str, object]:
    error = None
    if result.status != "healthy":
        error = build_api_error(
            result.error_code or "source_unavailable",
            category=result.error_category,
            diagnostics=_probe_diagnostics(result.capability_code),
        )
    return {
        "stream_key": result.capability_code.removeprefix("data.source."),
        "kind": result.kind,
        "status": result.status,
        "latency_ms": result.latency_ms,
        "error_category": result.error_category,
        "error_code": result.error_code,
        "error": error,
    }


def _health_read(
    observation: SourceControlHealthObservation, capability_code: str
) -> dict[str, object]:
    diagnostics = _probe_diagnostics(capability_code)
    stream_namespace = "wos" if diagnostics["authority"] == "wealth_os" else "wq"
    error = None
    if observation.status != "healthy":
        error = build_api_error(
            observation.error_code or "source_unavailable",
            category=observation.error_category,
            diagnostics=diagnostics,
        )
    return {
        "id": observation.id,
        "source_id": observation.source_id,
        "source_stream_id": f"{stream_namespace}:{capability_code}",
        "kind": observation.kind,
        "status": observation.status,
        "latency_ms": observation.latency_ms,
        "error_category": observation.error_category,
        "error_code": observation.error_code,
        "error": error,
        "quota_summary": {},
        "observed_schema_hash": None,
        "checked_at": observation.checked_at,
    }


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode().rstrip("=")


def _is_due(
    last_checked_at: datetime | None,
    *,
    now: datetime,
    interval_seconds: int,
) -> bool:
    if last_checked_at is None:
        return True
    comparable = last_checked_at
    if comparable.tzinfo is None and now.tzinfo is not None:
        comparable = comparable.replace(tzinfo=now.tzinfo)
    return comparable <= now - timedelta(seconds=interval_seconds)


def _decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        return int(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    except (ValueError, UnicodeDecodeError):
        raise CatalogCursorError("来源目录分页位置无效。") from None


__all__ = ("SourceControlConflictError", "SourceControlService")
