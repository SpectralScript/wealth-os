"""已配置 Source、SourceStream 与健康事实领域模型。"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from urllib.parse import urlparse
from uuid import UUID

from app.domain.data.canonical import ContentHash
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.identifiers import ConnectorCode, SourceKey, StreamKey

_ACTOR_REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@/-]*")
_ERROR_CODE_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


def _validate_id(value: str, *, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} 必须是字符串。")
    try:
        UUID(value)
    except (ValueError, AttributeError):
        raise ValueError(f"{field_name} 必须是规范 UUID。") from None


def _validate_revision(value: int, *, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} 必须是整数。")
    if not 1 <= value <= 2_147_483_647:
        raise ValueError(f"{field_name} 必须在 1 到 2147483647 之间。")


def _validate_aware_datetime(value: datetime | None, *, field_name: str) -> None:
    if value is not None and (
        not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None
    ):
        raise ValueError(f"{field_name} 必须为空或带明确时区。")


def _validate_actor_ref(value: str, *, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 160
        or _ACTOR_REF_PATTERN.fullmatch(value) is None
    ):
        raise ValueError(f"{field_name} 必须是长度不超过 160 的稳定主体引用。")


class SourceEnvironment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class SourceHealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class HealthCheckKind(StrEnum):
    CONNECTIVITY = "connectivity"
    AUTHENTICATION = "authentication"
    CAPABILITY = "capability"
    SCHEMA = "schema"
    QUOTA = "quota"


class HealthErrorCategory(StrEnum):
    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    CONFIGURATION = "configuration"
    NETWORK = "network"
    QUOTA_EXHAUSTED = "quota_exhausted"
    RATE_LIMITED = "rate_limited"
    SCHEMA_DRIFT = "schema_drift"
    TIMEOUT = "timeout"
    UPSTREAM = "upstream"
    UNKNOWN = "unknown"


class SourceConfigurationAction(StrEnum):
    SOURCE_CREATED = "source_created"
    SOURCE_UPDATED = "source_updated"
    SOURCE_STREAM_CONFIGURED = "source_stream_configured"
    SOURCE_STREAM_ENABLED = "source_stream_enabled"
    SOURCE_STREAM_DISABLED = "source_stream_disabled"


@dataclass(frozen=True, slots=True)
class CredentialRef:
    """只定位安全凭证条目，不承载或展示凭证值。"""

    value: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.value, str) or not 1 <= len(self.value) <= 500:
            raise ValueError("credential_ref 必须是长度不超过 500 的 vault URI。")
        parsed = urlparse(self.value)
        if (
            parsed.scheme != "vault"
            or not parsed.netloc
            or not parsed.path.strip("/")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "credential_ref 必须是无用户信息、查询和片段的 vault://<mount>/<path>。"
            )

    def __repr__(self) -> str:
        return "CredentialRef('vault://***')"

    def to_persistence_value(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class Source:
    id: str
    connector_code: ConnectorCode
    connector_revision: int
    source_key: SourceKey
    name: str
    environment: SourceEnvironment
    credential_ref: CredentialRef = field(repr=False)
    config: Mapping[str, object] = field(repr=False)
    enabled: bool
    health_status: SourceHealthStatus
    last_checked_at: datetime | None
    quota_policy: Mapping[str, object] = field(repr=False)
    compliance_policy: Mapping[str, object] = field(repr=False)
    created_by: str
    updated_by: str
    lock_version: int
    health_check_interval_seconds: int = 3600

    def __post_init__(self) -> None:
        _validate_id(self.id, field_name="source.id")
        if not isinstance(self.connector_code, ConnectorCode):
            raise TypeError("source.connector_code 必须是 ConnectorCode。")
        _validate_revision(self.connector_revision, field_name="connector_revision")
        if not isinstance(self.source_key, SourceKey):
            raise TypeError("source.source_key 必须是 SourceKey。")
        if not isinstance(self.name, str) or not 1 <= len(self.name.strip()) <= 160:
            raise ValueError("source.name 必须是长度不超过 160 的非空字符串。")
        if not isinstance(self.environment, SourceEnvironment):
            raise TypeError("source.environment 必须是 SourceEnvironment。")
        if not isinstance(self.credential_ref, CredentialRef):
            raise TypeError("source.credential_ref 必须是 CredentialRef。")
        if not isinstance(self.enabled, bool):
            raise TypeError("source.enabled 必须是 bool。")
        if not isinstance(self.health_status, SourceHealthStatus):
            raise TypeError("source.health_status 必须是 SourceHealthStatus。")
        _validate_aware_datetime(self.last_checked_at, field_name="source.last_checked_at")
        _validate_actor_ref(self.created_by, field_name="source.created_by")
        _validate_actor_ref(self.updated_by, field_name="source.updated_by")
        _validate_revision(self.lock_version, field_name="source.lock_version")
        if (
            not isinstance(self.health_check_interval_seconds, int)
            or isinstance(self.health_check_interval_seconds, bool)
            or not 300 <= self.health_check_interval_seconds <= 604800
        ):
            raise ValueError(
                "source.health_check_interval_seconds 必须是 300 到 604800 之间的整数。"
            )
        object.__setattr__(
            self,
            "config",
            freeze_non_secret_json(self.config, field="source.config"),
        )
        object.__setattr__(
            self,
            "quota_policy",
            freeze_non_secret_json(self.quota_policy, field="source.quota_policy"),
        )
        object.__setattr__(
            self,
            "compliance_policy",
            freeze_non_secret_json(
                self.compliance_policy,
                field="source.compliance_policy",
            ),
        )

    def to_log_value(self) -> dict[str, object]:
        return {
            "source_id": self.id,
            "source_key": self.source_key.value,
            "connector_code": self.connector_code.value,
            "connector_revision": self.connector_revision,
            "environment": self.environment.value,
            "enabled": self.enabled,
            "health_status": self.health_status.value,
            "health_check_interval_seconds": self.health_check_interval_seconds,
            "lock_version": self.lock_version,
        }

    @property
    def is_retired(self) -> bool:
        marker = self.compliance_policy.get("_platform_retirement")
        return (
            isinstance(marker, Mapping)
            and marker.get("status") == "deleted"
            and isinstance(marker.get("retired_at"), str)
        )


@dataclass(frozen=True, slots=True)
class SourceStream:
    id: str
    source_id: str
    source_key: SourceKey
    connector_code: ConnectorCode
    connector_revision: int
    stream_definition_id: str
    stream_key: StreamKey
    stream_revision: int
    enabled: bool
    rate_limit_override: Mapping[str, object]
    timeout_override: Mapping[str, object]
    coverage_constraints: Mapping[str, object]
    permission_evidence: Mapping[str, object] = field(repr=False)
    health_status: SourceHealthStatus
    last_schema_probe_at: datetime | None
    lock_version: int

    def __post_init__(self) -> None:
        _validate_id(self.id, field_name="source_stream.id")
        _validate_id(self.source_id, field_name="source_stream.source_id")
        _validate_id(
            self.stream_definition_id,
            field_name="source_stream.stream_definition_id",
        )
        if not isinstance(self.source_key, SourceKey):
            raise TypeError("source_stream.source_key 必须是 SourceKey。")
        if not isinstance(self.connector_code, ConnectorCode):
            raise TypeError("source_stream.connector_code 必须是 ConnectorCode。")
        _validate_revision(self.connector_revision, field_name="connector_revision")
        if not isinstance(self.stream_key, StreamKey):
            raise TypeError("source_stream.stream_key 必须是 StreamKey。")
        _validate_revision(self.stream_revision, field_name="stream_revision")
        if not isinstance(self.enabled, bool):
            raise TypeError("source_stream.enabled 必须是 bool。")
        if not isinstance(self.health_status, SourceHealthStatus):
            raise TypeError("source_stream.health_status 必须是 SourceHealthStatus。")
        _validate_aware_datetime(
            self.last_schema_probe_at,
            field_name="source_stream.last_schema_probe_at",
        )
        _validate_revision(self.lock_version, field_name="source_stream.lock_version")
        for field_name in (
            "rate_limit_override",
            "timeout_override",
            "coverage_constraints",
            "permission_evidence",
        ):
            object.__setattr__(
                self,
                field_name,
                freeze_non_secret_json(
                    getattr(self, field_name),
                    field=f"source_stream.{field_name}",
                ),
            )

    def to_log_value(self) -> dict[str, object]:
        return {
            "source_stream_id": self.id,
            "source_id": self.source_id,
            "source_key": self.source_key.value,
            "stream_definition_id": self.stream_definition_id,
            "stream_key": self.stream_key.value,
            "enabled": self.enabled,
            "health_status": self.health_status.value,
            "lock_version": self.lock_version,
        }


@dataclass(frozen=True, slots=True)
class SourceHealthCheck:
    id: str
    source_id: str
    source_stream_id: str
    kind: HealthCheckKind
    status: SourceHealthStatus
    latency_ms: int
    error_category: HealthErrorCategory | None
    error_code: str | None
    quota_summary: Mapping[str, object]
    observed_schema_hash: ContentHash | None
    checked_at: datetime

    def __post_init__(self) -> None:
        _validate_id(self.id, field_name="source_health_check.id")
        _validate_id(self.source_id, field_name="source_health_check.source_id")
        _validate_id(
            self.source_stream_id,
            field_name="source_health_check.source_stream_id",
        )
        if not isinstance(self.kind, HealthCheckKind):
            raise TypeError("source_health_check.kind 必须是 HealthCheckKind。")
        if (
            not isinstance(self.status, SourceHealthStatus)
            or self.status is SourceHealthStatus.UNKNOWN
        ):
            raise ValueError("健康检查事实 status 只能是 healthy、degraded 或 unhealthy。")
        if isinstance(self.latency_ms, bool) or not isinstance(self.latency_ms, int):
            raise TypeError("source_health_check.latency_ms 必须是整数。")
        if not 0 <= self.latency_ms <= 86_400_000:
            raise ValueError("source_health_check.latency_ms 必须在 0 到 86400000 之间。")
        if self.status is SourceHealthStatus.HEALTHY:
            if self.error_category is not None or self.error_code is not None:
                raise ValueError("healthy 检查不能携带错误分类或错误代码。")
        elif not isinstance(self.error_category, HealthErrorCategory):
            raise ValueError("非 healthy 检查必须携带 HealthErrorCategory。")
        if self.error_code is not None and (
            len(self.error_code) > 96 or _ERROR_CODE_PATTERN.fullmatch(self.error_code) is None
        ):
            raise ValueError("error_code 必须是长度不超过 96 的小写 snake_case。")
        if self.observed_schema_hash is not None and not isinstance(
            self.observed_schema_hash,
            ContentHash,
        ):
            raise TypeError("observed_schema_hash 必须为空或 ContentHash。")
        if (
            self.kind is HealthCheckKind.SCHEMA
            and self.status is SourceHealthStatus.HEALTHY
            and self.observed_schema_hash is None
        ):
            raise ValueError("healthy schema 检查必须保存 observed_schema_hash。")
        if self.kind is not HealthCheckKind.SCHEMA and self.observed_schema_hash is not None:
            raise ValueError("只有 schema 检查可以保存 observed_schema_hash。")
        _validate_aware_datetime(self.checked_at, field_name="source_health_check.checked_at")
        object.__setattr__(
            self,
            "quota_summary",
            freeze_non_secret_json(
                self.quota_summary,
                field="source_health_check.quota_summary",
            ),
        )


_SOURCE_CHANGE_FIELDS = frozenset(
    {
        "compliance_policy",
        "config",
        "connector_revision",
        "enabled",
        "environment",
        "health_check_interval_seconds",
        "name",
        "quota_policy",
        "source_key",
        "vault_binding",
    }
)
_STREAM_CHANGE_FIELDS = frozenset(
    {
        "coverage_constraints",
        "enabled",
        "permission_evidence",
        "rate_limit_override",
        "stream_definition",
        "timeout_override",
    }
)


@dataclass(frozen=True, slots=True)
class SourceConfigurationAuditEvent:
    """Source 运行配置的只追加审计事实；只记录字段名，不保存 before/after 值。"""

    id: str
    source_id: str
    source_stream_id: str | None
    action: SourceConfigurationAction
    changes: Mapping[str, object] = field(repr=False)
    actor: str
    occurred_at: datetime

    def __post_init__(self) -> None:
        _validate_id(self.id, field_name="source_configuration_audit.id")
        _validate_id(self.source_id, field_name="source_configuration_audit.source_id")
        if self.source_stream_id is not None:
            _validate_id(
                self.source_stream_id,
                field_name="source_configuration_audit.source_stream_id",
            )
        if not isinstance(self.action, SourceConfigurationAction):
            raise TypeError("source_configuration_audit.action 必须是 SourceConfigurationAction。")
        stream_action = self.action in {
            SourceConfigurationAction.SOURCE_STREAM_CONFIGURED,
            SourceConfigurationAction.SOURCE_STREAM_ENABLED,
            SourceConfigurationAction.SOURCE_STREAM_DISABLED,
        }
        if stream_action != (self.source_stream_id is not None):
            raise ValueError("SourceStream 审计动作与 source_stream_id 上下文不一致。")
        _validate_actor_ref(self.actor, field_name="source_configuration_audit.actor")
        if not isinstance(self.occurred_at, datetime):
            raise TypeError("source_configuration_audit.occurred_at 必须是 datetime。")
        _validate_aware_datetime(
            self.occurred_at,
            field_name="source_configuration_audit.occurred_at",
        )
        changes = freeze_non_secret_json(
            self.changes,
            field="source_configuration_audit.changes",
        )
        if set(changes) != {"changed_fields", "vault_binding_changed"}:
            raise ValueError(
                "source_configuration_audit.changes 只能包含字段名和 vault 绑定变化标记。"
            )
        changed_fields = changes["changed_fields"]
        if not isinstance(changed_fields, tuple) or not changed_fields:
            raise ValueError("source_configuration_audit.changed_fields 必须是非空数组。")
        if any(not isinstance(value, str) for value in changed_fields):
            raise TypeError("source_configuration_audit.changed_fields 只能包含字符串。")
        allowed_fields = _STREAM_CHANGE_FIELDS if stream_action else _SOURCE_CHANGE_FIELDS
        normalized_fields = tuple(sorted(changed_fields))
        if (
            len(normalized_fields) != len(set(normalized_fields))
            or not set(normalized_fields) <= allowed_fields
        ):
            raise ValueError("source_configuration_audit.changed_fields 包含重复或未知字段。")
        vault_binding_changed = changes["vault_binding_changed"]
        if not isinstance(vault_binding_changed, bool):
            raise TypeError("source_configuration_audit.vault_binding_changed 必须是 bool。")
        if stream_action and vault_binding_changed:
            raise ValueError("SourceStream 审计不能声明 vault 绑定变化。")
        object.__setattr__(
            self,
            "changes",
            freeze_non_secret_json(
                {
                    "changed_fields": normalized_fields,
                    "vault_binding_changed": vault_binding_changed,
                },
                field="source_configuration_audit.changes",
            ),
        )

    def to_log_value(self) -> Mapping[str, object]:
        return {
            "audit_event_id": self.id,
            "source_id": self.source_id,
            "source_stream_id": self.source_stream_id,
            "action": self.action.value,
            "changes": self.changes,
            "actor": self.actor,
            "occurred_at": self.occurred_at.isoformat(),
        }
