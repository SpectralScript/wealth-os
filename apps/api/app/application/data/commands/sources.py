"""Source 配置、探测与健康事实投影的事务型应用服务。"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from math import isfinite
from typing import Protocol, runtime_checkable
from uuid import uuid4

from jsonschema import Draft202012Validator  # type: ignore[import-untyped]
from jsonschema.exceptions import SchemaError, ValidationError  # type: ignore[import-untyped]

from app.application.data.unit_of_work import (
    DataConcurrencyError,
    DataPersistenceError,
    DataPlatformUnitOfWork,
    DataPlatformUnitOfWorkFactory,
)
from app.domain.data import (
    ConnectorCode,
    ContentHash,
    CredentialRef,
    HealthCheckKind,
    HealthErrorCategory,
    PublishedDefinitionStatus,
    Source,
    SourceConfigurationAction,
    SourceConfigurationAuditEvent,
    SourceEnvironment,
    SourceHealthCheck,
    SourceHealthStatus,
    SourceKey,
    SourceStream,
    StreamDefinition,
    StreamKey,
    to_canonical_value,
)


class SourceControlError(RuntimeError):
    """Source 控制平面的稳定应用错误基类。"""


class SourceNotFoundError(SourceControlError):
    """Source、SourceStream 或已发布定义不存在。"""


class SourceConflictError(SourceControlError):
    """稳定身份、状态或唯一约束发生冲突。"""


class SourceValidationError(SourceControlError):
    """输入不符合 Connector 或 Source 领域契约。"""


class SourceControlConcurrencyError(SourceConflictError):
    """Source 配置或健康投影的乐观并发版本已过期。"""


class SourceProbeRejectedError(SourceControlError):
    """Source 当前状态不允许执行探测。"""


@dataclass(frozen=True, slots=True)
class SourceRead:
    """面向 API/Agent 的安全 Source DTO；永不返回 vault 引用或凭证值。"""

    id: str
    connector_code: str
    connector_revision: int
    source_key: str
    name: str
    environment: str
    credential_configured: bool
    config: Mapping[str, object]
    enabled: bool
    health_status: str
    last_checked_at: datetime | None
    quota_policy: Mapping[str, object]
    compliance_policy: Mapping[str, object]
    created_by: str
    updated_by: str
    lock_version: int


@dataclass(frozen=True, slots=True)
class SourceStreamRead:
    id: str
    source_id: str
    stream_definition_id: str
    stream_key: str
    stream_revision: int
    enabled: bool
    rate_limit_override: Mapping[str, object]
    timeout_override: Mapping[str, object]
    coverage_constraints: Mapping[str, object]
    permission_evidence: Mapping[str, object]
    health_status: str
    last_schema_probe_at: datetime | None
    lock_version: int


@dataclass(frozen=True, slots=True)
class SourceHealthCheckRead:
    id: str
    source_id: str
    source_stream_id: str
    kind: str
    status: str
    latency_ms: int
    error_category: str | None
    error_code: str | None
    quota_summary: Mapping[str, object]
    observed_schema_hash: str | None
    checked_at: datetime


@dataclass(frozen=True, slots=True)
class SourceConfigurationAuditRead:
    id: str
    source_id: str
    source_stream_id: str | None
    action: str
    changed_fields: tuple[str, ...]
    vault_binding_changed: bool
    actor: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class SourceMutationResult:
    source: SourceRead
    changed: bool


@dataclass(frozen=True, slots=True)
class SourceStreamMutationResult:
    source_stream: SourceStreamRead
    changed: bool


@dataclass(frozen=True, slots=True)
class CreateSourceCommand:
    connector_code: ConnectorCode
    connector_revision: int
    source_key: SourceKey
    name: str
    environment: SourceEnvironment
    credential_ref: CredentialRef = field(repr=False)
    config: Mapping[str, object] = field(repr=False)
    enabled: bool
    quota_policy: Mapping[str, object] = field(repr=False)
    compliance_policy: Mapping[str, object] = field(repr=False)
    actor: str


@dataclass(frozen=True, slots=True)
class UpdateSourceCommand:
    source_id: str
    expected_lock_version: int
    actor: str
    name: str | None = None
    environment: SourceEnvironment | None = None
    credential_ref: CredentialRef | None = field(default=None, repr=False)
    config: Mapping[str, object] | None = field(default=None, repr=False)
    enabled: bool | None = None
    quota_policy: Mapping[str, object] | None = field(default=None, repr=False)
    compliance_policy: Mapping[str, object] | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class ConfigureSourceStreamCommand:
    source_id: str
    stream_key: StreamKey
    stream_revision: int
    enabled: bool
    rate_limit_override: Mapping[str, object]
    timeout_override: Mapping[str, object]
    coverage_constraints: Mapping[str, object]
    permission_evidence: Mapping[str, object] = field(repr=False)
    actor: str
    expected_lock_version: int | None = None


@dataclass(frozen=True, slots=True)
class SetSourceStreamEnabledCommand:
    source_stream_id: str
    enabled: bool
    expected_lock_version: int
    actor: str


@dataclass(frozen=True, slots=True)
class SourceProbeTarget:
    """交给 Connector adapter 的运行目标；默认 repr 与日志表示均不暴露配置。"""

    source_id: str
    source_stream_id: str
    connector_code: ConnectorCode
    connector_revision: int
    stream_definition: StreamDefinition
    credential_ref: CredentialRef = field(repr=False)
    source_config: Mapping[str, object] = field(repr=False)
    quota_policy: Mapping[str, object] = field(repr=False)
    rate_limit_override: Mapping[str, object] = field(repr=False)
    timeout_override: Mapping[str, object] = field(repr=False)

    def to_log_value(self) -> Mapping[str, object]:
        return {
            "source_id": self.source_id,
            "source_stream_id": self.source_stream_id,
            "connector_code": self.connector_code.value,
            "connector_revision": self.connector_revision,
            "stream_definition_id": self.stream_definition.id,
        }


@dataclass(frozen=True, slots=True)
class SourceProbeObservation:
    kind: HealthCheckKind
    status: SourceHealthStatus
    latency_ms: int
    error_category: HealthErrorCategory | None = None
    error_code: str | None = None
    quota_summary: Mapping[str, object] = field(default_factory=dict)
    observed_schema_hash: ContentHash | None = None


@runtime_checkable
class SourceProbeGateway(Protocol):
    """运行时 Connector adapter 的最小探测端口。"""

    def probe(self, target: SourceProbeTarget) -> SourceProbeObservation: ...


@dataclass(frozen=True, slots=True)
class StreamHealthProjection:
    health_status: SourceHealthStatus
    last_checked_at: datetime | None
    last_schema_probe_at: datetime | None


@dataclass(frozen=True, slots=True)
class SourceHealthProjection:
    health_status: SourceHealthStatus
    last_checked_at: datetime | None


@dataclass(frozen=True, slots=True)
class SourceProbeResult:
    source: SourceRead
    source_stream: SourceStreamRead
    health_check: SourceHealthCheckRead


@dataclass(frozen=True, slots=True)
class SourceHealthRebuildResult:
    source: SourceRead
    source_streams: tuple[SourceStreamRead, ...]
    changed: bool


class SourceHealthProjector:
    """只依赖健康事实的确定性投影器。"""

    _STATUS_WEIGHT = {
        SourceHealthStatus.HEALTHY: 0,
        SourceHealthStatus.UNKNOWN: 1,
        SourceHealthStatus.DEGRADED: 2,
        SourceHealthStatus.UNHEALTHY: 3,
    }

    @classmethod
    def stream(
        cls,
        health_checks: Sequence[SourceHealthCheck],
    ) -> StreamHealthProjection:
        latest: dict[HealthCheckKind, SourceHealthCheck] = {}
        for health_check in health_checks:
            current = latest.get(health_check.kind)
            if current is None or (health_check.checked_at, health_check.id) > (
                current.checked_at,
                current.id,
            ):
                latest[health_check.kind] = health_check
        if not latest:
            return StreamHealthProjection(
                health_status=SourceHealthStatus.UNKNOWN,
                last_checked_at=None,
                last_schema_probe_at=None,
            )
        facts = tuple(latest.values())
        schema = latest.get(HealthCheckKind.SCHEMA)
        return StreamHealthProjection(
            health_status=max(
                (item.status for item in facts),
                key=cls._STATUS_WEIGHT.__getitem__,
            ),
            last_checked_at=max(item.checked_at for item in facts),
            last_schema_probe_at=None if schema is None else schema.checked_at,
        )

    @classmethod
    def source(
        cls,
        *,
        enabled: bool,
        enabled_streams: Sequence[StreamHealthProjection],
    ) -> SourceHealthProjection:
        timestamps = tuple(
            item.last_checked_at for item in enabled_streams if item.last_checked_at is not None
        )
        last_checked_at = max(timestamps) if timestamps else None
        if not enabled or not enabled_streams:
            return SourceHealthProjection(
                health_status=SourceHealthStatus.UNKNOWN,
                last_checked_at=last_checked_at,
            )
        return SourceHealthProjection(
            health_status=max(
                (item.health_status for item in enabled_streams),
                key=cls._STATUS_WEIGHT.__getitem__,
            ),
            last_checked_at=last_checked_at,
        )


class SourceManager:
    """管理 Source 与 SourceStream 配置，所有变化同时写入安全审计事实。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))

    def create(self, command: CreateSourceCommand) -> SourceMutationResult:
        with self._unit_of_work_factory() as unit_of_work:
            connector = unit_of_work.source_connectors.get_revision(
                command.connector_code,
                command.connector_revision,
            )
            if connector is None:
                raise SourceNotFoundError("指定的 SourceConnector 修订不存在。")
            if connector.status is not PublishedDefinitionStatus.ACTIVE:
                raise SourceConflictError("只有 active SourceConnector 修订可以创建 Source。")
            if unit_of_work.sources.get_by_key(command.source_key) is not None:
                raise SourceConflictError("source_key 已被占用。")
            self._validate_config(command.config, connector.config_schema)
            try:
                source = Source(
                    id=self._id_factory(),
                    connector_code=command.connector_code,
                    connector_revision=command.connector_revision,
                    source_key=command.source_key,
                    name=command.name,
                    environment=command.environment,
                    credential_ref=command.credential_ref,
                    config=command.config,
                    enabled=command.enabled,
                    health_status=SourceHealthStatus.UNKNOWN,
                    last_checked_at=None,
                    quota_policy=command.quota_policy,
                    compliance_policy=command.compliance_policy,
                    created_by=command.actor,
                    updated_by=command.actor,
                    lock_version=1,
                )
                audit = self._audit(
                    source_id=source.id,
                    source_stream_id=None,
                    action=SourceConfigurationAction.SOURCE_CREATED,
                    changed_fields=(
                        "compliance_policy",
                        "config",
                        "enabled",
                        "environment",
                        "name",
                        "quota_policy",
                        "source_key",
                        "vault_binding",
                    ),
                    vault_binding_changed=True,
                    actor=command.actor,
                )
            except (TypeError, ValueError) as exc:
                raise SourceValidationError(str(exc)) from None
            unit_of_work.sources.add(source)
            unit_of_work.source_configuration_audits.append(audit)
            self._commit(unit_of_work)
            return SourceMutationResult(source=_source_read(source), changed=True)

    def update(self, command: UpdateSourceCommand) -> SourceMutationResult:
        with self._unit_of_work_factory() as unit_of_work:
            source = self._source(unit_of_work.sources.get(command.source_id))
            if source.lock_version != command.expected_lock_version:
                raise SourceControlConcurrencyError("Source lock_version 已过期。")
            connector = unit_of_work.source_connectors.get_revision(
                source.connector_code,
                source.connector_revision,
            )
            if connector is None:
                raise SourceNotFoundError("Source 引用的 SourceConnector 修订不存在。")
            if command.config is not None:
                self._validate_config(command.config, connector.config_schema)

            changed_fields: list[str] = []
            for field_name in (
                "name",
                "environment",
                "config",
                "enabled",
                "quota_policy",
                "compliance_policy",
            ):
                candidate = getattr(command, field_name)
                if candidate is not None and candidate != getattr(source, field_name):
                    changed_fields.append(field_name)
            vault_binding_changed = (
                command.credential_ref is not None
                and command.credential_ref != source.credential_ref
            )
            if vault_binding_changed:
                changed_fields.append("vault_binding")
            if not changed_fields:
                return SourceMutationResult(source=_source_read(source), changed=False)
            try:
                updated = replace(
                    source,
                    name=command.name if command.name is not None else source.name,
                    environment=(
                        command.environment
                        if command.environment is not None
                        else source.environment
                    ),
                    credential_ref=(
                        command.credential_ref
                        if command.credential_ref is not None
                        else source.credential_ref
                    ),
                    config=command.config if command.config is not None else source.config,
                    enabled=command.enabled if command.enabled is not None else source.enabled,
                    quota_policy=(
                        command.quota_policy
                        if command.quota_policy is not None
                        else source.quota_policy
                    ),
                    compliance_policy=(
                        command.compliance_policy
                        if command.compliance_policy is not None
                        else source.compliance_policy
                    ),
                    updated_by=command.actor,
                    lock_version=source.lock_version + 1,
                )
                audit = self._audit(
                    source_id=source.id,
                    source_stream_id=None,
                    action=SourceConfigurationAction.SOURCE_UPDATED,
                    changed_fields=tuple(changed_fields),
                    vault_binding_changed=vault_binding_changed,
                    actor=command.actor,
                )
            except (TypeError, ValueError) as exc:
                raise SourceValidationError(str(exc)) from None
            if not unit_of_work.sources.update(
                updated,
                expected_lock_version=command.expected_lock_version,
            ):
                raise SourceControlConcurrencyError("Source lock_version 已过期。")
            unit_of_work.source_configuration_audits.append(audit)
            self._commit(unit_of_work)
            return SourceMutationResult(source=_source_read(updated), changed=True)

    def configure_stream(
        self,
        command: ConfigureSourceStreamCommand,
    ) -> SourceStreamMutationResult:
        with self._unit_of_work_factory() as unit_of_work:
            source = self._source(unit_of_work.sources.get(command.source_id))
            definition = unit_of_work.stream_definitions.get_revision(
                source.connector_code,
                source.connector_revision,
                command.stream_key,
                command.stream_revision,
            )
            if definition is None:
                raise SourceNotFoundError("指定的 StreamDefinition 修订不存在。")
            if definition.status is not PublishedDefinitionStatus.ACTIVE:
                raise SourceConflictError("只有 active StreamDefinition 修订可以配置。")
            if command.enabled and not source.enabled:
                raise SourceConflictError("已停用 Source 不能启用 SourceStream。")
            current = unit_of_work.source_streams.get_by_definition(
                source.id,
                definition.id,
            )
            if current is None:
                if command.expected_lock_version is not None:
                    raise SourceControlConcurrencyError("SourceStream 尚不存在，不能比较版本。")
                try:
                    configured = SourceStream(
                        id=self._id_factory(),
                        source_id=source.id,
                        source_key=source.source_key,
                        connector_code=source.connector_code,
                        connector_revision=source.connector_revision,
                        stream_definition_id=definition.id,
                        stream_key=definition.stream_key,
                        stream_revision=definition.revision,
                        enabled=command.enabled,
                        rate_limit_override=command.rate_limit_override,
                        timeout_override=command.timeout_override,
                        coverage_constraints=command.coverage_constraints,
                        permission_evidence=command.permission_evidence,
                        health_status=SourceHealthStatus.UNKNOWN,
                        last_schema_probe_at=None,
                        lock_version=1,
                    )
                    audit = self._audit(
                        source_id=source.id,
                        source_stream_id=configured.id,
                        action=SourceConfigurationAction.SOURCE_STREAM_CONFIGURED,
                        changed_fields=(
                            "coverage_constraints",
                            "enabled",
                            "permission_evidence",
                            "rate_limit_override",
                            "stream_definition",
                            "timeout_override",
                        ),
                        vault_binding_changed=False,
                        actor=command.actor,
                    )
                except (TypeError, ValueError) as exc:
                    raise SourceValidationError(str(exc)) from None
                unit_of_work.source_streams.add(configured)
                unit_of_work.source_configuration_audits.append(audit)
                self._commit(unit_of_work)
                return SourceStreamMutationResult(
                    source_stream=_source_stream_read(configured),
                    changed=True,
                )

            changed_fields = [
                field_name
                for field_name in (
                    "enabled",
                    "rate_limit_override",
                    "timeout_override",
                    "coverage_constraints",
                    "permission_evidence",
                )
                if getattr(current, field_name) != getattr(command, field_name)
            ]
            if not changed_fields:
                return SourceStreamMutationResult(
                    source_stream=_source_stream_read(current),
                    changed=False,
                )
            if command.expected_lock_version != current.lock_version:
                raise SourceControlConcurrencyError("SourceStream lock_version 已过期。")
            try:
                configured = replace(
                    current,
                    enabled=command.enabled,
                    rate_limit_override=command.rate_limit_override,
                    timeout_override=command.timeout_override,
                    coverage_constraints=command.coverage_constraints,
                    permission_evidence=command.permission_evidence,
                    lock_version=current.lock_version + 1,
                )
                audit = self._audit(
                    source_id=source.id,
                    source_stream_id=current.id,
                    action=SourceConfigurationAction.SOURCE_STREAM_CONFIGURED,
                    changed_fields=tuple(changed_fields),
                    vault_binding_changed=False,
                    actor=command.actor,
                )
            except (TypeError, ValueError) as exc:
                raise SourceValidationError(str(exc)) from None
            if not unit_of_work.source_streams.update(
                configured,
                expected_lock_version=current.lock_version,
            ):
                raise SourceControlConcurrencyError("SourceStream lock_version 已过期。")
            unit_of_work.source_configuration_audits.append(audit)
            self._commit(unit_of_work)
            return SourceStreamMutationResult(
                source_stream=_source_stream_read(configured),
                changed=True,
            )

    def set_stream_enabled(
        self,
        command: SetSourceStreamEnabledCommand,
    ) -> SourceStreamMutationResult:
        with self._unit_of_work_factory() as unit_of_work:
            current = unit_of_work.source_streams.get(command.source_stream_id)
            if current is None:
                raise SourceNotFoundError("SourceStream 不存在。")
            if current.lock_version != command.expected_lock_version:
                raise SourceControlConcurrencyError("SourceStream lock_version 已过期。")
            if current.enabled == command.enabled:
                return SourceStreamMutationResult(
                    source_stream=_source_stream_read(current),
                    changed=False,
                )
            source = self._source(unit_of_work.sources.get(current.source_id))
            if command.enabled and not source.enabled:
                raise SourceConflictError("已停用 Source 不能启用 SourceStream。")
            try:
                updated = replace(
                    current,
                    enabled=command.enabled,
                    lock_version=current.lock_version + 1,
                )
                audit = self._audit(
                    source_id=source.id,
                    source_stream_id=current.id,
                    action=(
                        SourceConfigurationAction.SOURCE_STREAM_ENABLED
                        if command.enabled
                        else SourceConfigurationAction.SOURCE_STREAM_DISABLED
                    ),
                    changed_fields=("enabled",),
                    vault_binding_changed=False,
                    actor=command.actor,
                )
            except (TypeError, ValueError) as exc:
                raise SourceValidationError(str(exc)) from None
            if not unit_of_work.source_streams.update(
                updated,
                expected_lock_version=current.lock_version,
            ):
                raise SourceControlConcurrencyError("SourceStream lock_version 已过期。")
            unit_of_work.source_configuration_audits.append(audit)
            self._commit(unit_of_work)
            return SourceStreamMutationResult(
                source_stream=_source_stream_read(updated),
                changed=True,
            )

    def get(self, source_id: str) -> SourceRead:
        with self._unit_of_work_factory() as unit_of_work:
            return _source_read(self._source(unit_of_work.sources.get(source_id)))

    def list_streams(self, source_id: str) -> tuple[SourceStreamRead, ...]:
        with self._unit_of_work_factory() as unit_of_work:
            self._source(unit_of_work.sources.get(source_id))
            return tuple(
                _source_stream_read(item)
                for item in unit_of_work.source_streams.list_by_source(source_id)
            )

    def list_audit(
        self,
        source_id: str,
        *,
        limit: int = 100,
    ) -> tuple[SourceConfigurationAuditRead, ...]:
        if not 1 <= limit <= 1000:
            raise SourceValidationError("limit 必须在 1 到 1000 之间。")
        with self._unit_of_work_factory() as unit_of_work:
            self._source(unit_of_work.sources.get(source_id))
            return tuple(
                _audit_read(item)
                for item in unit_of_work.source_configuration_audits.list_for_source(
                    source_id,
                    limit=limit,
                )
            )

    @staticmethod
    def _source(source: Source | None) -> Source:
        if source is None:
            raise SourceNotFoundError("Source 不存在。")
        return source

    @staticmethod
    def _validate_config(
        config: Mapping[str, object],
        schema: Mapping[str, object],
    ) -> None:
        try:
            schema_value = to_canonical_value(schema)
            config_value = to_canonical_value(config)
            Draft202012Validator.check_schema(schema_value)
            Draft202012Validator(schema_value).validate(config_value)
        except SchemaError:
            raise SourceValidationError("SourceConnector config_schema 无效。") from None
        except (TypeError, ValueError, ValidationError):
            raise SourceValidationError("Source config 不符合 SourceConnector 契约。") from None

    def _audit(
        self,
        *,
        source_id: str,
        source_stream_id: str | None,
        action: SourceConfigurationAction,
        changed_fields: tuple[str, ...],
        vault_binding_changed: bool,
        actor: str,
    ) -> SourceConfigurationAuditEvent:
        return SourceConfigurationAuditEvent(
            id=self._id_factory(),
            source_id=source_id,
            source_stream_id=source_stream_id,
            action=action,
            changes={
                "changed_fields": changed_fields,
                "vault_binding_changed": vault_binding_changed,
            },
            actor=actor,
            occurred_at=self._clock(),
        )

    @staticmethod
    def _commit(unit_of_work: DataPlatformUnitOfWork) -> None:
        try:
            unit_of_work.commit()
        except DataConcurrencyError:
            raise SourceControlConcurrencyError("Source 事务发生并发冲突。") from None
        except DataPersistenceError:
            raise SourceControlError("Source 事务持久化失败。") from None


@dataclass(frozen=True, slots=True)
class _ProbeSnapshot:
    target: SourceProbeTarget
    source_lock_version: int
    source_stream_lock_version: int


class SourceHealthService:
    """在短事务外执行探测，在单一写事务内追加事实并推进可重放投影。"""

    def __init__(
        self,
        unit_of_work_factory: DataPlatformUnitOfWorkFactory,
        probe_gateway: SourceProbeGateway,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self._unit_of_work_factory = unit_of_work_factory
        self._probe_gateway = probe_gateway
        self._clock = clock or (lambda: datetime.now(UTC))
        self._id_factory = id_factory or (lambda: str(uuid4()))

    def probe(self, source_stream_id: str) -> SourceProbeResult:
        snapshot = self._probe_snapshot(source_stream_id)
        try:
            observation = self._probe_gateway.probe(snapshot.target)
        except Exception:
            observation = SourceProbeObservation(
                kind=HealthCheckKind.CONNECTIVITY,
                status=SourceHealthStatus.UNHEALTHY,
                latency_ms=0,
                error_category=HealthErrorCategory.UNKNOWN,
                error_code="probe_execution_failed",
            )
        health_check = self._health_check(snapshot.target, observation)

        with self._unit_of_work_factory() as unit_of_work:
            source = unit_of_work.sources.get(snapshot.target.source_id)
            source_stream = unit_of_work.source_streams.get(snapshot.target.source_stream_id)
            if source is None or source_stream is None:
                raise SourceNotFoundError("探测目标在写入前已不存在。")
            if (
                source.lock_version != snapshot.source_lock_version
                or source_stream.lock_version != snapshot.source_stream_lock_version
            ):
                raise SourceControlConcurrencyError("探测目标配置在执行期间发生变化。")
            if not source.enabled or not source_stream.enabled:
                raise SourceProbeRejectedError("已停用 Source 或 SourceStream 不能写入探测事实。")

            stream_projections: dict[str, StreamHealthProjection] = {}
            streams = tuple(unit_of_work.source_streams.list_by_source(source.id))
            for item in streams:
                facts = list(unit_of_work.source_health_checks.latest_by_kind(item.id))
                if item.id == source_stream.id:
                    facts.append(health_check)
                stream_projections[item.id] = SourceHealthProjector.stream(facts)
            stream_projection = stream_projections[source_stream.id]
            source_projection = SourceHealthProjector.source(
                enabled=source.enabled,
                enabled_streams=tuple(
                    stream_projections[item.id] for item in streams if item.enabled
                ),
            )
            unit_of_work.source_health_checks.append(health_check)
            if not unit_of_work.source_streams.update_health_projection(
                source_stream.id,
                health_status=stream_projection.health_status,
                last_schema_probe_at=stream_projection.last_schema_probe_at,
                expected_lock_version=source_stream.lock_version,
            ):
                raise SourceControlConcurrencyError("SourceStream 健康投影发生并发冲突。")
            if not unit_of_work.sources.update_health_projection(
                source.id,
                health_status=source_projection.health_status,
                last_checked_at=source_projection.last_checked_at,
                expected_lock_version=source.lock_version,
            ):
                raise SourceControlConcurrencyError("Source 健康投影发生并发冲突。")
            self._commit(unit_of_work)
            projected_stream = replace(
                source_stream,
                health_status=stream_projection.health_status,
                last_schema_probe_at=stream_projection.last_schema_probe_at,
                lock_version=source_stream.lock_version + 1,
            )
            projected_source = replace(
                source,
                health_status=source_projection.health_status,
                last_checked_at=source_projection.last_checked_at,
                lock_version=source.lock_version + 1,
            )
            return SourceProbeResult(
                source=_source_read(projected_source),
                source_stream=_source_stream_read(projected_stream),
                health_check=_health_check_read(health_check),
            )

    def rebuild(self, source_id: str) -> SourceHealthRebuildResult:
        with self._unit_of_work_factory() as unit_of_work:
            source = unit_of_work.sources.get(source_id)
            if source is None:
                raise SourceNotFoundError("Source 不存在。")
            streams = tuple(unit_of_work.source_streams.list_by_source(source.id))
            projections = {
                item.id: SourceHealthProjector.stream(
                    unit_of_work.source_health_checks.latest_by_kind(item.id)
                )
                for item in streams
            }
            changed = False
            rebuilt_streams: list[SourceStream] = []
            for item in streams:
                projection = projections[item.id]
                if (
                    item.health_status != projection.health_status
                    or item.last_schema_probe_at != projection.last_schema_probe_at
                ):
                    if not unit_of_work.source_streams.update_health_projection(
                        item.id,
                        health_status=projection.health_status,
                        last_schema_probe_at=projection.last_schema_probe_at,
                        expected_lock_version=item.lock_version,
                    ):
                        raise SourceControlConcurrencyError(
                            "SourceStream 健康投影重建发生并发冲突。"
                        )
                    item = replace(
                        item,
                        health_status=projection.health_status,
                        last_schema_probe_at=projection.last_schema_probe_at,
                        lock_version=item.lock_version + 1,
                    )
                    changed = True
                rebuilt_streams.append(item)
            source_projection = SourceHealthProjector.source(
                enabled=source.enabled,
                enabled_streams=tuple(projections[item.id] for item in streams if item.enabled),
            )
            if (
                source.health_status != source_projection.health_status
                or source.last_checked_at != source_projection.last_checked_at
            ):
                if not unit_of_work.sources.update_health_projection(
                    source.id,
                    health_status=source_projection.health_status,
                    last_checked_at=source_projection.last_checked_at,
                    expected_lock_version=source.lock_version,
                ):
                    raise SourceControlConcurrencyError("Source 健康投影重建发生并发冲突。")
                source = replace(
                    source,
                    health_status=source_projection.health_status,
                    last_checked_at=source_projection.last_checked_at,
                    lock_version=source.lock_version + 1,
                )
                changed = True
            if changed:
                self._commit(unit_of_work)
            return SourceHealthRebuildResult(
                source=_source_read(source),
                source_streams=tuple(_source_stream_read(item) for item in rebuilt_streams),
                changed=changed,
            )

    def _probe_snapshot(self, source_stream_id: str) -> _ProbeSnapshot:
        with self._unit_of_work_factory() as unit_of_work:
            source_stream = unit_of_work.source_streams.get(source_stream_id)
            if source_stream is None:
                raise SourceNotFoundError("SourceStream 不存在。")
            source = unit_of_work.sources.get(source_stream.source_id)
            if source is None:
                raise SourceNotFoundError("SourceStream 引用的 Source 不存在。")
            if not source.enabled or not source_stream.enabled:
                raise SourceProbeRejectedError("已停用 Source 或 SourceStream 不能执行探测。")
            connector = unit_of_work.source_connectors.get_revision(
                source.connector_code,
                source.connector_revision,
            )
            definition = unit_of_work.stream_definitions.get_revision(
                source.connector_code,
                source.connector_revision,
                source_stream.stream_key,
                source_stream.stream_revision,
            )
            if connector is None or definition is None:
                raise SourceNotFoundError("探测目标引用的 Connector 契约不存在。")
            if (
                connector.status is not PublishedDefinitionStatus.ACTIVE
                or definition.status is not PublishedDefinitionStatus.ACTIVE
            ):
                raise SourceProbeRejectedError("非 active Connector 契约不能执行探测。")
            return _ProbeSnapshot(
                target=SourceProbeTarget(
                    source_id=source.id,
                    source_stream_id=source_stream.id,
                    connector_code=source.connector_code,
                    connector_revision=source.connector_revision,
                    stream_definition=definition,
                    credential_ref=source.credential_ref,
                    source_config=source.config,
                    quota_policy=source.quota_policy,
                    rate_limit_override=source_stream.rate_limit_override,
                    timeout_override=source_stream.timeout_override,
                ),
                source_lock_version=source.lock_version,
                source_stream_lock_version=source_stream.lock_version,
            )

    def _health_check(
        self,
        target: SourceProbeTarget,
        observation: SourceProbeObservation,
    ) -> SourceHealthCheck:
        if not isinstance(observation, SourceProbeObservation):
            return self._invalid_health_check(target)
        normalized = replace(
            observation,
            quota_summary=self._safe_quota_summary(observation.quota_summary),
        )
        if (
            normalized.kind is HealthCheckKind.SCHEMA
            and normalized.status is SourceHealthStatus.HEALTHY
            and normalized.observed_schema_hash != target.stream_definition.response_schema_hash
        ):
            normalized = replace(
                normalized,
                status=SourceHealthStatus.UNHEALTHY,
                error_category=HealthErrorCategory.SCHEMA_DRIFT,
                error_code="response_schema_hash_mismatch",
            )
        try:
            return SourceHealthCheck(
                id=self._id_factory(),
                source_id=target.source_id,
                source_stream_id=target.source_stream_id,
                kind=normalized.kind,
                status=normalized.status,
                latency_ms=normalized.latency_ms,
                error_category=normalized.error_category,
                error_code=normalized.error_code,
                quota_summary=normalized.quota_summary,
                observed_schema_hash=normalized.observed_schema_hash,
                checked_at=self._clock(),
            )
        except (TypeError, ValueError):
            return self._invalid_health_check(target)

    @staticmethod
    def _safe_quota_summary(value: object) -> Mapping[str, object]:
        """只保留固定统计字段，避免 Connector 把响应正文或凭证塞入健康事实。"""

        if not isinstance(value, Mapping):
            return {}
        result: dict[str, object] = {}
        for key in ("limit", "remaining", "used", "window_seconds"):
            item = value.get(key)
            if (
                isinstance(item, (int, float))
                and not isinstance(item, bool)
                and isfinite(item)
                and item >= 0
            ):
                result[key] = item
        for key in ("reset_at", "resets_at"):
            item = value.get(key)
            if not isinstance(item, str):
                continue
            try:
                parsed = datetime.fromisoformat(item.replace("Z", "+00:00"))
            except ValueError:
                continue
            if parsed.tzinfo is not None and parsed.utcoffset() is not None:
                result[key] = item
        return result

    def _invalid_health_check(self, target: SourceProbeTarget) -> SourceHealthCheck:
        return SourceHealthCheck(
            id=self._id_factory(),
            source_id=target.source_id,
            source_stream_id=target.source_stream_id,
            kind=HealthCheckKind.CONNECTIVITY,
            status=SourceHealthStatus.UNHEALTHY,
            latency_ms=0,
            error_category=HealthErrorCategory.UNKNOWN,
            error_code="invalid_probe_observation",
            quota_summary={},
            observed_schema_hash=None,
            checked_at=self._clock(),
        )

    @staticmethod
    def _commit(unit_of_work: DataPlatformUnitOfWork) -> None:
        try:
            unit_of_work.commit()
        except DataConcurrencyError:
            raise SourceControlConcurrencyError("Source 健康事务发生并发冲突。") from None
        except DataPersistenceError:
            raise SourceControlError("Source 健康事务持久化失败。") from None


def _source_read(source: Source) -> SourceRead:
    return SourceRead(
        id=source.id,
        connector_code=source.connector_code.value,
        connector_revision=source.connector_revision,
        source_key=source.source_key.value,
        name=source.name,
        environment=source.environment.value,
        credential_configured=True,
        config=source.config,
        enabled=source.enabled,
        health_status=source.health_status.value,
        last_checked_at=source.last_checked_at,
        quota_policy=source.quota_policy,
        compliance_policy=source.compliance_policy,
        created_by=source.created_by,
        updated_by=source.updated_by,
        lock_version=source.lock_version,
    )


def _source_stream_read(source_stream: SourceStream) -> SourceStreamRead:
    return SourceStreamRead(
        id=source_stream.id,
        source_id=source_stream.source_id,
        stream_definition_id=source_stream.stream_definition_id,
        stream_key=source_stream.stream_key.value,
        stream_revision=source_stream.stream_revision,
        enabled=source_stream.enabled,
        rate_limit_override=source_stream.rate_limit_override,
        timeout_override=source_stream.timeout_override,
        coverage_constraints=source_stream.coverage_constraints,
        permission_evidence=source_stream.permission_evidence,
        health_status=source_stream.health_status.value,
        last_schema_probe_at=source_stream.last_schema_probe_at,
        lock_version=source_stream.lock_version,
    )


def _health_check_read(health_check: SourceHealthCheck) -> SourceHealthCheckRead:
    return SourceHealthCheckRead(
        id=health_check.id,
        source_id=health_check.source_id,
        source_stream_id=health_check.source_stream_id,
        kind=health_check.kind.value,
        status=health_check.status.value,
        latency_ms=health_check.latency_ms,
        error_category=(
            None if health_check.error_category is None else health_check.error_category.value
        ),
        error_code=health_check.error_code,
        quota_summary=health_check.quota_summary,
        observed_schema_hash=(
            None
            if health_check.observed_schema_hash is None
            else health_check.observed_schema_hash.value
        ),
        checked_at=health_check.checked_at,
    )


def _audit_read(event: SourceConfigurationAuditEvent) -> SourceConfigurationAuditRead:
    changed_fields = event.changes["changed_fields"]
    assert isinstance(changed_fields, tuple)
    vault_binding_changed = event.changes["vault_binding_changed"]
    assert isinstance(vault_binding_changed, bool)
    return SourceConfigurationAuditRead(
        id=event.id,
        source_id=event.source_id,
        source_stream_id=event.source_stream_id,
        action=event.action.value,
        changed_fields=changed_fields,
        vault_binding_changed=vault_binding_changed,
        actor=event.actor,
        occurred_at=event.occurred_at,
    )
