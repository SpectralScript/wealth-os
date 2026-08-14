"""SourceConnector 与 StreamDefinition 的隔离 SQLAlchemy 模型。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import cast
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates
from sqlalchemy.orm.state import InstanceState

from app.domain.data import (
    AssetCheckCode,
    AssetCheckEvaluatorRef,
    AssetKey,
    CapabilityCode,
    CredentialRef,
    DefinitionCode,
    FallbackPolicy,
    MaterializationResourcePolicy,
    MixedSourceMode,
    MixedSourcePolicy,
    PartitionPlannerRegistryKey,
    Purpose,
    QualityDimension,
    SourceCoverageFilter,
    TransformRegistryKey,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.materializations import freeze_materialization_json
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase

_PUBLISHED_STATUSES = ("active", "deprecated", "retired")
_STATUS_TRANSITIONS = {
    "active": "deprecated",
    "deprecated": "retired",
}


class DefinitionRevisionMutationError(ValueError):
    """试图原地改写代码发布的定义修订。"""


class ImmutableHealthFactError(ValueError):
    """试图修改或删除已经追加的健康检查事实。"""


class AssetIdentityMutationError(ValueError):
    """试图删除或改写 DataAsset 的稳定身份。"""


class ContractRevisionMutationError(ValueError):
    """试图越过 DataContract 修订生命周期原地改写定义。"""


class MaterializationRevisionMutationError(ValueError):
    """试图改写已冻结的物化定义或其输入。"""


class SourceSelectionPolicyRevisionMutationError(ValueError):
    """试图改写已冻结的来源选择政策或候选项。"""


class AssetCheckDefinitionRevisionMutationError(ValueError):
    """试图改写已冻结的资产检查定义。"""


class QualityPolicyRevisionMutationError(ValueError):
    """试图改写已冻结的质量政策或有序检查项。"""


class ImmutableAssetCheckResultError(ValueError):
    """试图修改或删除已经追加的资产检查结果事实。"""


class QualityIssueMutationError(ValueError):
    """试图绕过质量问题处置状态机或修改冻结证据。"""


def _new_id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _required_integer(
    value: dict[str, object],
    key: str,
) -> int:
    item = value.get(key)
    if isinstance(item, bool) or not isinstance(item, int):
        raise TypeError(f"{key} 必须是整数。")
    return item


def _required_boolean(
    value: dict[str, object],
    key: str,
) -> bool:
    item = value.get(key)
    if not isinstance(item, bool):
        raise TypeError(f"{key} 必须是 bool。")
    return item


def _required_string(
    value: dict[str, object],
    key: str,
) -> str:
    item = value.get(key)
    if not isinstance(item, str):
        raise TypeError(f"{key} 必须是字符串。")
    return item


def _required_number(
    value: dict[str, object],
    key: str,
) -> float:
    item = value.get(key)
    if isinstance(item, bool) or not isinstance(item, (int, float)):
        raise TypeError(f"{key} 必须是数值。")
    return float(item)


def _required_string_list(
    value: dict[str, object],
    key: str,
) -> list[str]:
    item = value.get(key)
    if not isinstance(item, list) or not all(isinstance(child, str) for child in item):
        raise TypeError(f"{key} 必须是字符串数组。")
    return item


def _validate_quality_gate_payload(
    value: dict[str, object],
    *,
    field_name: str,
) -> None:
    expected = {
        "max_warning_count",
        "max_warning_ratio",
        "max_error_count",
        "max_error_ratio",
        "required_dimensions",
        "block_on_critical",
    }
    if set(value) != expected:
        raise ValueError(f"{field_name} 只能包含受控质量门禁字段。")
    warning_count = _required_integer(value, "max_warning_count")
    error_count = _required_integer(value, "max_error_count")
    warning_ratio = _required_number(value, "max_warning_ratio")
    error_ratio = _required_number(value, "max_error_ratio")
    if warning_count < 0 or error_count < 0:
        raise ValueError(f"{field_name} 的 finding 数量阈值必须为非负整数。")
    if not 0 <= warning_ratio <= 1 or not 0 <= error_ratio <= 1:
        raise ValueError(f"{field_name} 的 finding 比例阈值必须在 0 到 1 之间。")
    dimensions = _required_string_list(value, "required_dimensions")
    parsed_dimensions = [QualityDimension(item) for item in dimensions]
    if not dimensions or len(parsed_dimensions) != len(set(parsed_dimensions)):
        raise ValueError(f"{field_name}.required_dimensions 必须非空且不能重复。")
    _required_boolean(value, "block_on_critical")


def _validate_quality_waiver_payload(value: dict[str, object]) -> None:
    expected = {
        "enabled",
        "allowed_approver_roles",
        "allowed_purposes",
        "max_duration_seconds",
        "approval_required",
        "distinct_approver_required",
    }
    if set(value) != expected:
        raise ValueError("waiver_policy 只能包含受控豁免字段。")
    enabled = _required_boolean(value, "enabled")
    roles = _required_string_list(value, "allowed_approver_roles")
    purposes = [Purpose(item) for item in _required_string_list(value, "allowed_purposes")]
    max_duration = _required_integer(value, "max_duration_seconds")
    approval_required = _required_boolean(value, "approval_required")
    distinct_required = _required_boolean(value, "distinct_approver_required")
    if len(roles) != len(set(roles)) or len(purposes) != len(set(purposes)):
        raise ValueError("waiver_policy 的角色和用途不能重复。")
    if enabled:
        if not roles or not purposes or max_duration < 1 or not approval_required:
            raise ValueError("启用 waive 必须声明审批角色、用途、有效期且强制审批。")
    elif roles or purposes or max_duration != 0 or approval_required or distinct_required:
        raise ValueError("禁用 waive 时权限、用途、期限和审批开关必须清空。")


class SourceConnectorModel(DataPlatformBase):
    __tablename__ = "source_connectors"
    __table_args__ = (
        UniqueConstraint("id", "code", name="uq_source_connectors_id_code"),
        UniqueConstraint("code", "revision"),
        UniqueConstraint("code", "connector_version"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint(
            "status IN ('active', 'deprecated', 'retired')",
            name="published_status",
        ),
        CheckConstraint(
            "implementation_ref NOT LIKE '%:%' AND implementation_ref NOT LIKE '%.%'",
            name="implementation_registry_key",
        ),
        Index(
            "uq_source_connectors_active_code",
            "code",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    code: Mapped[str] = mapped_column(String(96), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    implementation_ref: Mapped[str] = mapped_column(String(96), nullable=False)
    connector_version: Mapped[str] = mapped_column(String(64), nullable=False)
    capability_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    config_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    credential_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    streams: Mapped[list[StreamDefinitionModel]] = relationship(
        back_populates="connector",
        passive_deletes=True,
    )


class StreamDefinitionModel(DataPlatformBase):
    __tablename__ = "stream_definitions"
    __table_args__ = (
        UniqueConstraint("id", "source_connector_id"),
        UniqueConstraint("source_connector_id", "stream_key", "revision"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint(
            "status IN ('active', 'deprecated', 'retired')",
            name="published_status",
        ),
        CheckConstraint(
            "pagination_mode IN ('none', 'offset', 'page', 'cursor', 'token', 'time_window')",
            name="pagination_mode",
        ),
        CheckConstraint("page_limit IS NULL OR page_limit >= 1", name="page_limit_positive"),
        CheckConstraint(
            "pagination_mode <> 'none' OR page_limit IS NULL",
            name="none_pagination_without_limit",
        ),
        Index(
            "uq_stream_definitions_active_key",
            "source_connector_id",
            "stream_key",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    source_connector_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.source_connectors.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    stream_key: Mapped[str] = mapped_column(String(128), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    capability_code: Mapped[str] = mapped_column(String(96), nullable=False)
    request_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    response_schema_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    pagination_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    page_limit: Mapped[int | None] = mapped_column(Integer)
    default_rate_limit_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    timeout_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    retry_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    supports_incremental: Mapped[bool] = mapped_column(Boolean, nullable=False)
    supports_backfill: Mapped[bool] = mapped_column(Boolean, nullable=False)
    license_scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    retention_constraints: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    connector: Mapped[SourceConnectorModel] = relationship(back_populates="streams")


class SourceModel(DataPlatformBase):
    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("source_key"),
        UniqueConstraint("id", "source_connector_id"),
        ForeignKeyConstraint(
            ["source_connector_id", "connector_code"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_connectors.id",
                f"{DATA_PLATFORM_SCHEMA}.source_connectors.code",
            ],
            name="fk_data_sources_connector_identity",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "environment IN ('development', 'test', 'staging', 'production')",
            name="environment",
        ),
        CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')",
            name="health_status",
        ),
        CheckConstraint(
            "health_check_interval_seconds BETWEEN 300 AND 604800",
            name="health_check_interval_seconds_range",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        Index("ix_data_sources_source_connector_id", "source_connector_id"),
        UniqueConstraint(
            "connector_code",
            name="uq_data_sources_connector_code",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    source_connector_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.source_connectors.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    connector_code: Mapped[str] = mapped_column(String(96), nullable=False)
    source_key: Mapped[str] = mapped_column(String(96), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    environment: Mapped[str] = mapped_column(String(24), nullable=False)
    credential_ref: Mapped[str] = mapped_column(String(500), nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    health_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    health_check_interval_seconds: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=3600,
        server_default=text("3600"),
    )
    quota_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    compliance_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(160), nullable=False)
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )
    __mapper_args__ = {"version_id_col": lock_version}

    connector: Mapped[SourceConnectorModel] = relationship(
        foreign_keys=[source_connector_id],
    )

    @validates("credential_ref")
    def _validate_credential_ref(self, _key: str, value: str) -> str:
        CredentialRef(value)
        return value

    @validates("config", "quota_policy", "compliance_policy")
    def _validate_non_secret_config(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"source.{key}")
        return value


class SourceStreamModel(DataPlatformBase):
    __tablename__ = "source_streams"
    __table_args__ = (
        UniqueConstraint("id", "source_id"),
        UniqueConstraint("source_id", "stream_definition_id"),
        ForeignKeyConstraint(
            ["source_id", "source_connector_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_sources.id",
                f"{DATA_PLATFORM_SCHEMA}.data_sources.source_connector_id",
            ],
            name="fk_source_streams_source_connector_source",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["stream_definition_id", "source_connector_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.stream_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.stream_definitions.source_connector_id",
            ],
            name="fk_source_streams_connector_stream_definition",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')",
            name="health_status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        Index("ix_source_streams_source_id", "source_id"),
        Index(
            "ix_source_streams_stream_definition_id",
            "stream_definition_id",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    stream_definition_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_connector_id: Mapped[str] = mapped_column(String(36), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    rate_limit_override: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    timeout_override: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    coverage_constraints: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    permission_evidence: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    health_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="unknown",
        server_default=text("'unknown'"),
    )
    last_schema_probe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )
    __mapper_args__ = {"version_id_col": lock_version}

    @validates(
        "rate_limit_override",
        "timeout_override",
        "coverage_constraints",
        "permission_evidence",
    )
    def _validate_non_secret_config(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"source_stream.{key}")
        return value


class SourceHealthCheckModel(DataPlatformBase):
    __tablename__ = "source_health_checks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_health_checks_source_stream",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "kind IN ('connectivity', 'authentication', 'capability', 'schema', 'quota')",
            name="kind",
        ),
        CheckConstraint(
            "status IN ('healthy', 'degraded', 'unhealthy')",
            name="status",
        ),
        CheckConstraint(
            "latency_ms >= 0 AND latency_ms <= 86400000",
            name="latency_range",
        ),
        CheckConstraint(
            "(status = 'healthy' AND error_category IS NULL AND error_code IS NULL) "
            "OR (status <> 'healthy' AND error_category IS NOT NULL)",
            name="error_consistency",
        ),
        Index(
            "ix_source_health_checks_stream_checked",
            "source_stream_id",
            "checked_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_stream_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(96))
    quota_summary: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    observed_schema_hash: Mapped[str | None] = mapped_column(String(71))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates("quota_summary")
    def _validate_quota_summary(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="source_health_check.quota_summary")
        return value


class DataAssetModel(DataPlatformBase):
    __tablename__ = "data_assets"
    __table_args__ = (
        UniqueConstraint("asset_key"),
        CheckConstraint(
            "asset_kind IN ('reference', 'timeseries', 'event', 'document', 'derived')",
            name="asset_kind",
        ),
        CheckConstraint(
            "data_layer IN ('source_replica', 'standard', 'derived', 'application_dataset')",
            name="data_layer",
        ),
        CheckConstraint(
            "classification IN ('public', 'internal', 'confidential', 'restricted')",
            name="classification",
        ),
        CheckConstraint(
            "visibility IN ('private', 'domain', 'organization', 'public')",
            name="visibility",
        ),
        CheckConstraint(
            "status IN ('active', 'deprecated', 'retired')",
            name="status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    asset_key: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(4000), nullable=False)
    domain: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    owner: Mapped[str] = mapped_column(String(160), nullable=False)
    asset_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    data_layer: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="standard",
        server_default=text("'standard'"),
        index=True,
    )
    asset_subtype: Mapped[str | None] = mapped_column(String(128))
    classification: Mapped[str] = mapped_column(String(24), nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="active",
        server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    contracts: Mapped[list[DataContractModel]] = relationship(
        back_populates="asset",
        passive_deletes=True,
    )
    source_selection_policies: Mapped[list[SourceSelectionPolicyModel]] = relationship(
        back_populates="asset",
        viewonly=True,
    )


class DataContractModel(DataPlatformBase):
    __tablename__ = "data_contracts"
    __table_args__ = (
        UniqueConstraint("id", "data_asset_id"),
        UniqueConstraint("data_asset_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="status",
        ),
        CheckConstraint(
            "compatibility IS NULL OR compatibility IN ('backward', 'forward', 'breaking')",
            name="compatibility",
        ),
        CheckConstraint(
            "(version = 1 AND compatibility IS NULL) "
            "OR (version > 1 AND compatibility IS NOT NULL)",
            name="compatibility_version",
        ),
        CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') AND published_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND published_at IS NULL)",
            name="published_status",
        ),
        Index(
            "uq_data_contracts_active_asset",
            "data_asset_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )
    schema_definition: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    schema_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    primary_key: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    entity_keys: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    grain: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    partition_spec: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    sort_spec: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    effective_time_field: Mapped[str] = mapped_column(String(128), nullable=False)
    known_time_field: Mapped[str] = mapped_column(String(128), nullable=False)
    ingested_time_field: Mapped[str] = mapped_column(String(128), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    frequency: Mapped[str] = mapped_column(String(64), nullable=False)
    currency_semantics: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    normalization_semantics: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    contract_constraints: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    freshness_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    retention_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    storage_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    preview_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    access_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    default_quality_policy_version_id: Mapped[str | None] = mapped_column(String(36))
    compatibility: Mapped[str | None] = mapped_column(String(24))
    definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    asset: Mapped[DataAssetModel] = relationship(back_populates="contracts")
    materialization_definitions: Mapped[list[MaterializationDefinitionModel]] = relationship(
        back_populates="contract",
        passive_deletes=True,
    )
    source_selection_policies: Mapped[list[SourceSelectionPolicyModel]] = relationship(
        back_populates="contract",
        passive_deletes=True,
    )

    @validates(
        "schema_definition",
        "grain",
        "partition_spec",
        "sort_spec",
        "currency_semantics",
        "normalization_semantics",
        "contract_constraints",
        "freshness_policy",
        "retention_policy",
        "storage_policy",
        "preview_policy",
        "access_policy",
    )
    def _validate_non_secret_contract_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"data_contract.{key}")
        return value


class MaterializationDefinitionModel(DataPlatformBase):
    __tablename__ = "materialization_definitions"
    __table_args__ = (
        UniqueConstraint("id", "data_contract_id"),
        UniqueConstraint("code", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("transform_version >= 1", name="transform_version_positive"),
        CheckConstraint(
            "status IN ('draft', 'testing', 'active', 'deprecated', 'retired')",
            name="status",
        ),
        CheckConstraint(
            "materialization_kind IN ('ingestion', 'transformation', 'import', 'document')",
            name="materialization_kind",
        ),
        CheckConstraint(
            "transform_ref NOT LIKE '%:%' AND transform_ref NOT LIKE '%.%'",
            name="transform_registry_key",
        ),
        CheckConstraint(
            "partition_planner_ref NOT LIKE '%:%' AND partition_planner_ref NOT LIKE '%.%'",
            name="partition_planner_registry_key",
        ),
        CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'testing') AND activated_at IS NULL)",
            name="activated_status",
        ),
        Index(
            "uq_materialization_definitions_active_code",
            "code",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "ix_materialization_definitions_contract",
            "data_contract_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_contract_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )
    materialization_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    transform_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    transform_version: Mapped[int] = mapped_column(Integer, nullable=False)
    code_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    parameter_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    default_parameters: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    output_schema_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    resource_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    partition_planner_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    asset_check_codes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    deterministic: Mapped[bool] = mapped_column(Boolean, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    contract: Mapped[DataContractModel] = relationship(back_populates="materialization_definitions")
    inputs: Mapped[list[MaterializationInputModel]] = relationship(
        back_populates="definition",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="MaterializationInputModel.sequence",
    )

    @validates(
        "parameter_schema",
        "default_parameters",
    )
    def _validate_definition_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_materialization_json(
            value,
            field_name=f"materialization_definition.{key}",
        )
        return value

    @validates("resource_policy")
    def _validate_resource_policy(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_materialization_json(
            value,
            field_name="materialization_definition.resource_policy",
        )
        MaterializationResourcePolicy(
            memory_mb=_required_integer(value, "memory_mb"),
            timeout_seconds=_required_integer(value, "timeout_seconds"),
            max_rows=_required_integer(value, "max_rows"),
            max_output_bytes=_required_integer(value, "max_output_bytes"),
        )
        if set(value) != {
            "memory_mb",
            "timeout_seconds",
            "max_rows",
            "max_output_bytes",
        }:
            raise ValueError("resource_policy 只能包含受控资源上限字段。")
        return value

    @validates("code")
    def _validate_definition_code(self, _key: str, value: str) -> str:
        DefinitionCode(value)
        return value

    @validates("transform_ref")
    def _validate_transform_ref(self, _key: str, value: str) -> str:
        TransformRegistryKey(value)
        return value

    @validates("partition_planner_ref")
    def _validate_partition_planner_ref(self, _key: str, value: str) -> str:
        PartitionPlannerRegistryKey(value)
        return value

    @validates("asset_check_codes")
    def _validate_asset_check_codes(
        self,
        _key: str,
        value: list[str],
    ) -> list[str]:
        codes = [AssetCheckCode(item) for item in value]
        if len(codes) != len(set(codes)):
            raise ValueError("asset_check_codes 不能重复。")
        return value


class MaterializationInputModel(DataPlatformBase):
    __tablename__ = "materialization_inputs"
    __table_args__ = (
        UniqueConstraint("materialization_definition_id", "sequence"),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint(
            "input_kind IN ('source_stream', 'asset_snapshot')",
            name="input_kind",
        ),
        CheckConstraint(
            "join_role IN ('primary', 'lookup', 'enrichment', 'cross_check')",
            name="join_role",
        ),
        CheckConstraint(
            "(input_kind = 'source_stream' "
            "AND stream_capability_code IS NOT NULL AND upstream_asset_key IS NULL) "
            "OR (input_kind = 'asset_snapshot' "
            "AND stream_capability_code IS NULL AND upstream_asset_key IS NOT NULL)",
            name="input_target",
        ),
        Index(
            "ix_materialization_inputs_upstream_asset",
            "upstream_asset_key",
        ),
    )

    materialization_definition_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )
    input_name: Mapped[str] = mapped_column(String(96), primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    input_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    stream_capability_code: Mapped[str | None] = mapped_column(String(96))
    upstream_asset_key: Mapped[str | None] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.asset_key",
            ondelete="RESTRICT",
        )
    )
    required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    join_role: Mapped[str] = mapped_column(String(24), nullable=False)
    request_mapping: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    selection_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    required_schema_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    allow_empty: Mapped[bool] = mapped_column(Boolean, nullable=False)
    completeness_rule: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)

    definition: Mapped[MaterializationDefinitionModel] = relationship(back_populates="inputs")

    @validates("input_name")
    def _validate_input_name(self, _key: str, value: str) -> str:
        DefinitionCode(value)
        return value

    @validates("stream_capability_code")
    def _validate_capability_code(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            CapabilityCode(value)
        return value

    @validates("upstream_asset_key")
    def _validate_upstream_asset_key(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            AssetKey(value)
        return value

    @validates("request_mapping", "selection_policy", "completeness_rule")
    def _validate_input_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_materialization_json(
            value,
            field_name=f"materialization_input.{key}",
        )
        return value


class SourceSelectionPolicyModel(DataPlatformBase):
    __tablename__ = "source_selection_policies"
    __table_args__ = (
        UniqueConstraint("id", "data_contract_id"),
        UniqueConstraint("data_contract_id", "version"),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_source_selection_policies_contract_asset",
            ondelete="RESTRICT",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="status",
        ),
        CheckConstraint(
            "selection_granularity IN ('run', 'market', 'partition', 'instrument')",
            name="selection_granularity",
        ),
        CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND activated_at IS NULL)",
            name="activated_status",
        ),
        Index(
            "uq_source_selection_policies_active_contract",
            "data_contract_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "ix_source_selection_policies_asset",
            "data_asset_id",
        ),
        Index(
            "ix_source_selection_policies_contract",
            "data_contract_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )
    selection_granularity: Mapped[str] = mapped_column(String(24), nullable=False)
    fallback_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    mixed_source_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    quality_thresholds: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    quota_budget: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    manual_approval_rules: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    asset: Mapped[DataAssetModel] = relationship(
        back_populates="source_selection_policies",
        viewonly=True,
    )
    contract: Mapped[DataContractModel] = relationship(back_populates="source_selection_policies")
    entries: Mapped[list[SourceSelectionPolicyEntryModel]] = relationship(
        back_populates="policy",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SourceSelectionPolicyEntryModel.priority",
    )

    @validates("fallback_policy")
    def _validate_fallback_policy(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="source_selection_policy.fallback_policy")
        if set(value) != {
            "enabled",
            "max_candidates_per_partition",
            "mark_degraded",
            "require_difference_evidence",
        }:
            raise ValueError("fallback_policy 只能包含受控故障转移字段。")
        FallbackPolicy(
            enabled=_required_boolean(value, "enabled"),
            max_candidates_per_partition=_required_integer(
                value,
                "max_candidates_per_partition",
            ),
            mark_degraded=_required_boolean(value, "mark_degraded"),
            require_difference_evidence=_required_boolean(
                value,
                "require_difference_evidence",
            ),
        )
        return value

    @validates("mixed_source_policy")
    def _validate_mixed_source_policy(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(
            value,
            field="source_selection_policy.mixed_source_policy",
        )
        if set(value) != {
            "mode",
            "manifest_attribution_required",
            "field_level_mixing_allowed",
        }:
            raise ValueError("mixed_source_policy 只能包含受控混源字段。")
        MixedSourcePolicy(
            mode=MixedSourceMode(_required_string(value, "mode")),
            manifest_attribution_required=_required_boolean(
                value,
                "manifest_attribution_required",
            ),
            field_level_mixing_allowed=_required_boolean(
                value,
                "field_level_mixing_allowed",
            ),
        )
        return value

    @validates("quality_thresholds", "quota_budget", "manual_approval_rules")
    def _validate_policy_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"source_selection_policy.{key}")
        return value


class SourceSelectionPolicyEntryModel(DataPlatformBase):
    __tablename__ = "source_selection_policy_entries"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_selection_policy_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.id",
                f"{DATA_PLATFORM_SCHEMA}.source_selection_policies.data_contract_id",
            ],
            name="fk_source_selection_entries_policy_contract",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_source_selection_entries_definition_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_selection_entries_source_stream",
            ondelete="RESTRICT",
        ),
        CheckConstraint("priority >= 1", name="priority_positive"),
        CheckConstraint(
            "role IN ('primary', 'fallback', 'cross_check')",
            name="role",
        ),
        Index(
            "ix_source_selection_entries_definition",
            "materialization_definition_id",
        ),
        Index(
            "ix_source_selection_entries_source",
            "source_id",
        ),
        Index(
            "ix_source_selection_entries_source_stream",
            "source_stream_id",
        ),
    )

    source_selection_policy_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
    )
    priority: Mapped[int] = mapped_column(Integer, primary_key=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )
    source_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_sources.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    source_stream_id: Mapped[str | None] = mapped_column(String(36))
    coverage_filter: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    policy: Mapped[SourceSelectionPolicyModel] = relationship(back_populates="entries")

    @validates("coverage_filter")
    def _validate_coverage_filter(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        frozen = freeze_non_secret_json(
            value,
            field="source_selection_entry.coverage_filter",
        )
        dimensions = frozen.get("dimensions")
        if not isinstance(dimensions, Mapping):
            raise ValueError("coverage_filter.dimensions 必须是 object。")
        normalized: dict[str, tuple[str, ...]] = {}
        for key, items in dimensions.items():
            if not isinstance(key, str) or not isinstance(items, (list, tuple)):
                raise ValueError("coverage_filter 维度必须映射到字符串数组。")
            if not all(isinstance(item, str) for item in items):
                raise ValueError("coverage_filter 维度值必须是字符串。")
            normalized[key] = tuple(items)
        SourceCoverageFilter(normalized)
        return value


class AssetCheckDefinitionModel(DataPlatformBase):
    __tablename__ = "asset_check_definitions"
    __table_args__ = (
        UniqueConstraint("code", "version"),
        UniqueConstraint("id", "code", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="status",
        ),
        CheckConstraint(
            "target_kind IN ('asset', 'materialization', 'source', 'cross_source', 'serving')",
            name="target_kind",
        ),
        CheckConstraint(
            "quality_dimension IN "
            "('validity', 'completeness', 'uniqueness', 'freshness', 'coverage', "
            "'identity', 'consistency', 'cross_source', 'business_rule')",
            name="quality_dimension",
        ),
        CheckConstraint(
            "default_severity IN ('warning', 'error', 'critical')",
            name="default_severity",
        ),
        CheckConstraint(
            "execution_phase IN ('pre_transform', 'post_transform', 'pre_release', 'scheduled')",
            name="execution_phase",
        ),
        CheckConstraint(
            "evaluator_ref NOT LIKE '%:%' AND evaluator_ref NOT LIKE '%.%'",
            name="evaluator_registry_key",
        ),
        CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND activated_at IS NULL)",
            name="activated_status",
        ),
        Index(
            "uq_asset_check_definitions_active_code",
            "code",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    code: Mapped[str] = mapped_column(String(96), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )
    target_kind: Mapped[str] = mapped_column(String(24), nullable=False)
    target_ref: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    quality_dimension: Mapped[str] = mapped_column(String(24), nullable=False)
    evaluator_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    parameters: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    default_severity: Mapped[str] = mapped_column(String(24), nullable=False)
    execution_phase: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_schema: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @validates("code")
    def _validate_check_code(self, _key: str, value: str) -> str:
        AssetCheckCode(value)
        return value

    @validates("evaluator_ref")
    def _validate_evaluator_ref(self, _key: str, value: str) -> str:
        AssetCheckEvaluatorRef(value)
        return value

    @validates("target_ref", "parameters", "evidence_schema")
    def _validate_definition_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"asset_check_definition.{key}")
        return value


class QualityPolicyVersionModel(DataPlatformBase):
    __tablename__ = "quality_policy_versions"
    __table_args__ = (
        UniqueConstraint("id", "data_contract_id"),
        UniqueConstraint("data_contract_id", "version"),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "status IN ('draft', 'validating', 'active', 'deprecated', 'retired')",
            name="status",
        ),
        CheckConstraint(
            "(status IN ('active', 'deprecated', 'retired') AND activated_at IS NOT NULL) "
            "OR (status IN ('draft', 'validating') AND activated_at IS NULL)",
            name="activated_status",
        ),
        Index(
            "uq_quality_policy_versions_active_contract",
            "data_contract_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        Index(
            "ix_quality_policy_versions_contract",
            "data_contract_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_contract_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="draft",
        server_default=text("'draft'"),
    )
    research_gate: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    production_gate: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    waiver_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deprecated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    check_specs: Mapped[list[QualityPolicyCheckSpecModel]] = relationship(
        back_populates="policy",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="QualityPolicyCheckSpecModel.sequence",
    )

    @validates("research_gate", "production_gate")
    def _validate_gate(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"quality_policy_version.{key}")
        _validate_quality_gate_payload(value, field_name=key)
        return value

    @validates("waiver_policy")
    def _validate_waiver_policy(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="quality_policy_version.waiver_policy")
        _validate_quality_waiver_payload(value)
        return value


class QualityPolicyCheckSpecModel(DataPlatformBase):
    __tablename__ = "quality_policy_check_specs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.id",
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_quality_policy_check_specs_policy_contract",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            [
                "asset_check_definition_id",
                "asset_check_code",
                "asset_check_version",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_check_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_check_definitions.code",
                f"{DATA_PLATFORM_SCHEMA}.asset_check_definitions.version",
            ],
            name="fk_quality_policy_check_specs_definition_version",
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "quality_policy_version_id",
            "asset_check_definition_id",
        ),
        UniqueConstraint(
            "quality_policy_version_id",
            "asset_check_code",
        ),
        CheckConstraint("sequence >= 1", name="sequence_positive"),
        CheckConstraint("asset_check_version >= 1", name="check_version_positive"),
        CheckConstraint(
            "severity_override IS NULL OR severity_override IN ('warning', 'error', 'critical')",
            name="severity_override",
        ),
        Index(
            "ix_quality_policy_check_specs_definition",
            "asset_check_definition_id",
        ),
    )

    quality_policy_version_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
    )
    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    asset_check_definition_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )
    asset_check_code: Mapped[str] = mapped_column(String(96), nullable=False)
    asset_check_version: Mapped[int] = mapped_column(Integer, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    severity_override: Mapped[str | None] = mapped_column(String(24))

    policy: Mapped[QualityPolicyVersionModel] = relationship(back_populates="check_specs")

    @validates("asset_check_code")
    def _validate_check_code(self, _key: str, value: str) -> str:
        AssetCheckCode(value)
        return value


class AssetCheckResultModel(DataPlatformBase):
    __tablename__ = "asset_check_results"
    __table_args__ = (
        UniqueConstraint("id", "data_asset_id", "data_contract_id"),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_asset_check_results_contract_asset",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["quality_policy_version_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.id",
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_versions.data_contract_id",
            ],
            name="fk_asset_check_results_policy_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["quality_policy_version_id", "asset_check_definition_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_check_specs.quality_policy_version_id",
                f"{DATA_PLATFORM_SCHEMA}.quality_policy_check_specs.asset_check_definition_id",
            ],
            name="fk_asset_check_results_policy_check",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_runs.id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.data_contract_id",
                f"{DATA_PLATFORM_SCHEMA}.data_runs.quality_policy_version_id",
            ],
            name="fk_asset_check_results_run_context",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "asset_materialization_id",
                "run_id",
                "data_asset_id",
                "data_contract_id",
                "quality_policy_version_id",
            ],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.run_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.data_contract_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_materializations.quality_policy_version_id",
            ],
            name="fk_asset_check_results_materialization_context",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('passed', 'failed', 'error', 'skipped')",
            name="status",
        ),
        CheckConstraint(
            "severity IN ('info', 'warning', 'error', 'critical')",
            name="severity",
        ),
        CheckConstraint("completed_at >= started_at", name="execution_time_order"),
        CheckConstraint(
            "(status = 'passed' AND severity = 'info') "
            "OR (status = 'failed' AND severity IN ('warning', 'error', 'critical') "
            "AND json_array_length(findings) > 0) "
            "OR (status = 'error' AND severity IN ('error', 'critical') "
            "AND result_message IS NOT NULL) "
            "OR (status = 'skipped' AND severity = 'info' "
            "AND json_array_length(findings) = 0 AND result_message IS NOT NULL)",
            name="status_evidence",
        ),
        Index("ix_asset_check_results_definition", "asset_check_definition_id"),
        Index("ix_asset_check_results_policy", "quality_policy_version_id"),
        Index("ix_asset_check_results_asset", "data_asset_id"),
        Index("ix_asset_check_results_contract", "data_contract_id"),
        Index("ix_asset_check_results_run", "run_id"),
        Index("ix_asset_check_results_materialization", "asset_materialization_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    asset_check_definition_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.asset_check_definitions.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    quality_policy_version_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False)
    asset_materialization_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
    )
    partition_key: Mapped[dict[str, str] | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    metrics: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    findings: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    evidence_refs: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    result_message: Mapped[str | None] = mapped_column(String(4000))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    result_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates("metrics")
    def _validate_metrics(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field="asset_check_result.metrics")
        return value

    @validates("partition_key")
    def _validate_partition_key(
        self,
        _key: str,
        value: dict[str, str] | None,
    ) -> dict[str, str] | None:
        if value is not None:
            from app.domain.data import PartitionKey

            PartitionKey(value)
        return value

    @validates("findings", "evidence_refs")
    def _validate_fact_list(
        self,
        key: str,
        value: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        frozen = freeze_non_secret_json(
            {"items": value},
            field=f"asset_check_result.{key}",
        )
        if not isinstance(frozen["items"], tuple):
            raise TypeError(f"asset_check_result.{key} 必须是数组。")
        return value


class QualityIssueModel(DataPlatformBase):
    __tablename__ = "quality_issues"
    __table_args__ = (
        UniqueConstraint("id", "data_asset_id", "data_contract_id"),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_quality_issues_contract_asset",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved', 'waived')",
            name="status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        CheckConstraint("updated_at >= created_at", name="updated_time_order"),
        CheckConstraint(
            "(status = 'open' AND owner IS NULL AND resolution IS NULL "
            "AND approved_by IS NULL AND acknowledged_at IS NULL "
            "AND resolved_at IS NULL AND waived_at IS NULL "
            "AND waiver_expires_at IS NULL "
            "AND json_array_length(applicable_purposes) = 0) "
            "OR (status = 'acknowledged' AND owner IS NOT NULL "
            "AND acknowledged_at IS NOT NULL AND resolution IS NULL "
            "AND approved_by IS NULL AND resolved_at IS NULL "
            "AND waived_at IS NULL AND waiver_expires_at IS NULL "
            "AND json_array_length(applicable_purposes) = 0) "
            "OR (status = 'resolved' AND owner IS NOT NULL "
            "AND resolution IS NOT NULL AND resolved_at IS NOT NULL "
            "AND approved_by IS NULL AND waived_at IS NULL "
            "AND waiver_expires_at IS NULL "
            "AND json_array_length(applicable_purposes) = 0) "
            "OR (status = 'waived' AND owner IS NOT NULL "
            "AND resolution IS NOT NULL AND approved_by IS NOT NULL "
            "AND waived_at IS NOT NULL AND waiver_expires_at > waived_at "
            "AND resolved_at IS NULL "
            "AND json_array_length(applicable_purposes) > 0)",
            name="status_evidence",
        ),
        Index("ix_quality_issues_asset", "data_asset_id"),
        Index("ix_quality_issues_contract", "data_contract_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.data_assets.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="open",
        server_default=text("'open'"),
        index=True,
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(String(8000), nullable=False)
    owner: Mapped[str | None] = mapped_column(String(160), index=True)
    resolution: Mapped[str | None] = mapped_column(String(8000))
    approved_by: Mapped[str | None] = mapped_column(String(160))
    applicable_purposes: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    waiver_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    waived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    result_links: Mapped[list[QualityIssueResultLinkModel]] = relationship(
        back_populates="issue",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @validates("applicable_purposes")
    def _validate_purposes(
        self,
        _key: str,
        value: list[str],
    ) -> list[str]:
        purposes = [Purpose(item) for item in value]
        if len(purposes) != len(set(purposes)):
            raise ValueError("applicable_purposes 不能重复。")
        return value


class QualityIssueResultLinkModel(DataPlatformBase):
    __tablename__ = "quality_issue_result_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["quality_issue_id", "data_asset_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.quality_issues.id",
                f"{DATA_PLATFORM_SCHEMA}.quality_issues.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.quality_issues.data_contract_id",
            ],
            name="fk_quality_issue_result_links_issue",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["asset_check_result_id", "data_asset_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.asset_check_results.id",
                f"{DATA_PLATFORM_SCHEMA}.asset_check_results.data_asset_id",
                f"{DATA_PLATFORM_SCHEMA}.asset_check_results.data_contract_id",
            ],
            name="fk_quality_issue_result_links_result",
            ondelete="RESTRICT",
        ),
    )

    quality_issue_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    asset_check_result_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    linked_by: Mapped[str] = mapped_column(String(160), nullable=False)

    issue: Mapped[QualityIssueModel] = relationship(back_populates="result_links")


type DefinitionModel = SourceConnectorModel | StreamDefinitionModel


def _prevent_definition_revision_mutation(target: DefinitionModel) -> None:
    state = cast(InstanceState[DefinitionModel], inspect(target))
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    if changed - {"status", "deprecated_at", "retired_at"}:
        raise DefinitionRevisionMutationError(
            "代码发布的 Connector/Stream 定义修订不可原地修改；必须追加新 revision。"
        )
    status_history = state.attrs.status.history
    old_status = status_history.deleted[0] if status_history.deleted else target.status
    new_status = target.status
    if _STATUS_TRANSITIONS.get(old_status) != new_status:
        raise DefinitionRevisionMutationError(
            f"定义生命周期不允许从 {old_status} 转移到 {new_status}。"
        )
    current_time = _utc_now()
    if new_status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif new_status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(SourceConnectorModel, "before_update")
def _protect_connector_revision(
    _mapper: object,
    _connection: object,
    target: SourceConnectorModel,
) -> None:
    _prevent_definition_revision_mutation(target)


@event.listens_for(StreamDefinitionModel, "before_update")
def _protect_stream_revision(
    _mapper: object,
    _connection: object,
    target: StreamDefinitionModel,
) -> None:
    _prevent_definition_revision_mutation(target)


def _reject_health_fact_mutation(_target: SourceHealthCheckModel) -> None:
    raise ImmutableHealthFactError("source_health_checks 是不可变追加事实，不能更新或删除。")


@event.listens_for(SourceHealthCheckModel, "before_update")
def _protect_health_fact_update(
    _mapper: object,
    _connection: object,
    target: SourceHealthCheckModel,
) -> None:
    _reject_health_fact_mutation(target)


@event.listens_for(SourceHealthCheckModel, "before_delete")
def _protect_health_fact_delete(
    _mapper: object,
    _connection: object,
    target: SourceHealthCheckModel,
) -> None:
    _reject_health_fact_mutation(target)


@event.listens_for(DataAssetModel, "before_update")
def _protect_asset_identity_update(
    _mapper: object,
    _connection: object,
    target: DataAssetModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    immutable_fields = {
        "id",
        "asset_key",
        "asset_kind",
        "data_layer",
        "asset_subtype",
        "created_at",
    }
    if changed & immutable_fields:
        raise AssetIdentityMutationError(
            "DataAsset 的 id、asset_key、asset_kind、data_layer、asset_subtype 和 created_at "
            "是永久身份，不能原地修改。"
        )
    if "status" not in changed:
        return
    history = state.attrs.status.history
    old_status = history.deleted[0] if history.deleted else target.status
    transitions = {"active": "deprecated", "deprecated": "retired"}
    if transitions.get(old_status) != target.status:
        raise AssetIdentityMutationError(
            f"DataAsset 生命周期不允许从 {old_status} 转移到 {target.status}。"
        )
    current_time = _utc_now()
    if target.status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif target.status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(DataAssetModel, "before_delete")
def _protect_asset_identity_delete(
    _mapper: object,
    _connection: object,
    _target: DataAssetModel,
) -> None:
    raise AssetIdentityMutationError("DataAsset 是永久目录身份，不能删除；请使用 retired。")


@event.listens_for(DataContractModel, "before_update")
def _protect_contract_revision_update(
    _mapper: object,
    _connection: object,
    target: DataContractModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    immutable_identity = {"id", "data_asset_id", "version", "created_by", "created_at"}
    if changed & immutable_identity:
        raise ContractRevisionMutationError(
            "DataContract 的资产、version、创建主体和创建时间不可原地修改。"
        )
    status_history = state.attrs.status.history
    old_status = status_history.deleted[0] if status_history.deleted else target.status
    new_status = target.status
    if old_status == "draft" and new_status == "draft":
        return
    allowed_transitions = {
        ("draft", "validating"): {"status"},
        ("validating", "draft"): {"status"},
        ("validating", "active"): {"status", "published_at"},
        ("active", "deprecated"): {"status", "deprecated_at"},
        ("deprecated", "retired"): {"status", "retired_at"},
    }
    allowed_changes = allowed_transitions.get((old_status, new_status))
    if allowed_changes is None or changed - allowed_changes:
        raise ContractRevisionMutationError(
            f"DataContract 不允许从 {old_status} 到 {new_status} 并原地改写定义；"
            "breaking 或其他定义变更必须创建新 version。"
        )
    current_time = _utc_now()
    if new_status == "active":
        target.published_at = target.published_at or current_time
    elif new_status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif new_status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(DataContractModel, "before_delete")
def _protect_published_contract_delete(
    _mapper: object,
    _connection: object,
    target: DataContractModel,
) -> None:
    if target.status != "draft":
        raise ContractRevisionMutationError("已进入验证或发布生命周期的 DataContract 不可删除。")


@event.listens_for(MaterializationDefinitionModel, "before_update")
def _protect_materialization_revision_update(
    _mapper: object,
    connection: Connection,
    target: MaterializationDefinitionModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    immutable_identity = {"id", "data_contract_id", "code", "version", "created_by", "created_at"}
    if changed & immutable_identity:
        raise MaterializationRevisionMutationError(
            "MaterializationDefinition 的 contract、code、version 和创建证据不可修改。"
        )
    status_history = state.attrs.status.history
    old_status = (
        status_history.deleted[0]
        if status_history.deleted
        else connection.execute(
            select(MaterializationDefinitionModel.status).where(
                MaterializationDefinitionModel.id == target.id
            )
        ).scalar_one()
    )
    new_status = target.status
    if old_status == "draft" and new_status == "draft":
        return
    allowed_transitions = {
        ("draft", "testing"): {"status"},
        ("testing", "draft"): {"status"},
        ("testing", "active"): {"status", "activated_at"},
        ("active", "deprecated"): {"status", "deprecated_at"},
        ("deprecated", "retired"): {"status", "retired_at"},
    }
    allowed_changes = allowed_transitions.get((old_status, new_status))
    if allowed_changes is None or changed - allowed_changes:
        raise MaterializationRevisionMutationError(
            f"MaterializationDefinition 不允许从 {old_status} 到 {new_status} 并改写定义；"
            "代码、输入、映射或默认参数变化必须创建新 version。"
        )
    current_time = _utc_now()
    if new_status == "active":
        target.activated_at = target.activated_at or current_time
    elif new_status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif new_status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(MaterializationDefinitionModel, "before_delete")
def _protect_published_materialization_delete(
    _mapper: object,
    _connection: object,
    target: MaterializationDefinitionModel,
) -> None:
    if target.status != "draft":
        raise MaterializationRevisionMutationError(
            "已进入测试或发布生命周期的 MaterializationDefinition 不可删除。"
        )


def _require_draft_materialization_parent(
    connection: Connection,
    target: MaterializationInputModel,
) -> None:
    status = connection.execute(
        select(MaterializationDefinitionModel.status).where(
            MaterializationDefinitionModel.id == target.materialization_definition_id
        )
    ).scalar_one_or_none()
    if status != "draft":
        raise MaterializationRevisionMutationError(
            "只有 draft MaterializationDefinition 可以增加、修改或删除输入。"
        )


@event.listens_for(MaterializationInputModel, "before_insert")
@event.listens_for(MaterializationInputModel, "before_update")
@event.listens_for(MaterializationInputModel, "before_delete")
def _protect_materialization_input_mutation(
    _mapper: object,
    connection: Connection,
    target: MaterializationInputModel,
) -> None:
    _require_draft_materialization_parent(connection, target)


@event.listens_for(SourceSelectionPolicyModel, "before_update")
def _protect_source_selection_policy_update(
    _mapper: object,
    connection: Connection,
    target: SourceSelectionPolicyModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    immutable_identity = {
        "id",
        "data_asset_id",
        "data_contract_id",
        "version",
        "created_by",
        "created_at",
    }
    if changed & immutable_identity:
        raise SourceSelectionPolicyRevisionMutationError(
            "SourceSelectionPolicy 的资产、契约、version 和创建证据不可修改。"
        )
    status_history = state.attrs.status.history
    old_status = (
        status_history.deleted[0]
        if status_history.deleted
        else connection.execute(
            select(SourceSelectionPolicyModel.status).where(
                SourceSelectionPolicyModel.id == target.id
            )
        ).scalar_one()
    )
    new_status = target.status
    if old_status == "draft" and new_status == "draft":
        return
    allowed_transitions = {
        ("draft", "validating"): {"status"},
        ("validating", "draft"): {"status"},
        ("validating", "active"): {"status", "activated_at"},
        ("active", "deprecated"): {"status", "deprecated_at"},
        ("deprecated", "retired"): {"status", "retired_at"},
    }
    allowed_changes = allowed_transitions.get((old_status, new_status))
    if allowed_changes is None or changed - allowed_changes:
        raise SourceSelectionPolicyRevisionMutationError(
            f"SourceSelectionPolicy 不允许从 {old_status} 到 {new_status} 并改写政策；"
            "来源角色、优先级、覆盖或混源规则变化必须创建新 version。"
        )
    current_time = _utc_now()
    if new_status == "active":
        target.activated_at = target.activated_at or current_time
    elif new_status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif new_status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(SourceSelectionPolicyModel, "before_delete")
def _protect_published_source_selection_policy_delete(
    _mapper: object,
    _connection: object,
    target: SourceSelectionPolicyModel,
) -> None:
    if target.status != "draft":
        raise SourceSelectionPolicyRevisionMutationError(
            "已进入验证或发布生命周期的 SourceSelectionPolicy 不可删除。"
        )


def _require_draft_source_selection_policy(
    connection: Connection,
    target: SourceSelectionPolicyEntryModel,
) -> None:
    status = connection.execute(
        select(SourceSelectionPolicyModel.status).where(
            SourceSelectionPolicyModel.id == target.source_selection_policy_id
        )
    ).scalar_one_or_none()
    if status != "draft":
        raise SourceSelectionPolicyRevisionMutationError(
            "只有 draft SourceSelectionPolicy 可以增加、修改或删除候选项。"
        )


@event.listens_for(SourceSelectionPolicyEntryModel, "before_insert")
@event.listens_for(SourceSelectionPolicyEntryModel, "before_update")
@event.listens_for(SourceSelectionPolicyEntryModel, "before_delete")
def _protect_source_selection_policy_entry_mutation(
    _mapper: object,
    connection: Connection,
    target: SourceSelectionPolicyEntryModel,
) -> None:
    _require_draft_source_selection_policy(connection, target)


@event.listens_for(AssetCheckDefinitionModel, "before_update")
def _protect_asset_check_definition_update(
    _mapper: object,
    connection: Connection,
    target: AssetCheckDefinitionModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    immutable_identity = {"id", "code", "version", "created_by", "created_at"}
    if changed & immutable_identity:
        raise AssetCheckDefinitionRevisionMutationError(
            "AssetCheckDefinition 的 code、version 和创建证据不可修改。"
        )
    old_status = connection.execute(
        select(AssetCheckDefinitionModel.status).where(AssetCheckDefinitionModel.id == target.id)
    ).scalar_one()
    new_status = target.status
    if old_status == "draft" and new_status == "draft":
        return
    allowed_transitions = {
        ("draft", "validating"): {"status"},
        ("validating", "draft"): {"status"},
        ("validating", "active"): {"status", "activated_at"},
        ("active", "deprecated"): {"status", "deprecated_at"},
        ("deprecated", "retired"): {"status", "retired_at"},
    }
    allowed_changes = allowed_transitions.get((old_status, new_status))
    if allowed_changes is None or changed - allowed_changes:
        raise AssetCheckDefinitionRevisionMutationError(
            f"AssetCheckDefinition 不允许从 {old_status} 到 {new_status} 并改写定义；"
            "检查目标、检查器、参数或证据 schema 变化必须创建新 version。"
        )
    current_time = _utc_now()
    if new_status == "active":
        target.activated_at = target.activated_at or current_time
    elif new_status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif new_status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(AssetCheckDefinitionModel, "before_delete")
def _protect_published_asset_check_definition_delete(
    _mapper: object,
    _connection: object,
    target: AssetCheckDefinitionModel,
) -> None:
    if target.status != "draft":
        raise AssetCheckDefinitionRevisionMutationError(
            "已进入验证或发布生命周期的 AssetCheckDefinition 不可删除。"
        )


@event.listens_for(QualityPolicyVersionModel, "before_update")
def _protect_quality_policy_update(
    _mapper: object,
    connection: Connection,
    target: QualityPolicyVersionModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    immutable_identity = {
        "id",
        "data_contract_id",
        "version",
        "created_by",
        "created_at",
    }
    if changed & immutable_identity:
        raise QualityPolicyRevisionMutationError(
            "QualityPolicyVersion 的 contract、version 和创建证据不可修改。"
        )
    old_status = connection.execute(
        select(QualityPolicyVersionModel.status).where(QualityPolicyVersionModel.id == target.id)
    ).scalar_one()
    new_status = target.status
    if old_status == "draft" and new_status == "draft":
        return
    allowed_transitions = {
        ("draft", "validating"): {"status"},
        ("validating", "draft"): {"status"},
        ("validating", "active"): {"status", "activated_at"},
        ("active", "deprecated"): {"status", "deprecated_at"},
        ("deprecated", "retired"): {"status", "retired_at"},
    }
    allowed_changes = allowed_transitions.get((old_status, new_status))
    if allowed_changes is None or changed - allowed_changes:
        raise QualityPolicyRevisionMutationError(
            f"QualityPolicyVersion 不允许从 {old_status} 到 {new_status} 并改写政策；"
            "检查清单、用途门禁或豁免规则变化必须创建新 version。"
        )
    current_time = _utc_now()
    if new_status == "active":
        target.activated_at = target.activated_at or current_time
    elif new_status == "deprecated":
        target.deprecated_at = target.deprecated_at or current_time
    elif new_status == "retired":
        target.retired_at = target.retired_at or current_time


@event.listens_for(QualityPolicyVersionModel, "before_delete")
def _protect_published_quality_policy_delete(
    _mapper: object,
    _connection: object,
    target: QualityPolicyVersionModel,
) -> None:
    if target.status != "draft":
        raise QualityPolicyRevisionMutationError(
            "已进入验证或发布生命周期的 QualityPolicyVersion 不可删除。"
        )


def _require_draft_quality_policy(
    connection: Connection,
    target: QualityPolicyCheckSpecModel,
) -> None:
    status = connection.execute(
        select(QualityPolicyVersionModel.status).where(
            QualityPolicyVersionModel.id == target.quality_policy_version_id
        )
    ).scalar_one_or_none()
    if status != "draft":
        raise QualityPolicyRevisionMutationError(
            "只有 draft QualityPolicyVersion 可以增加、修改或删除检查项。"
        )


@event.listens_for(QualityPolicyCheckSpecModel, "before_insert")
@event.listens_for(QualityPolicyCheckSpecModel, "before_update")
@event.listens_for(QualityPolicyCheckSpecModel, "before_delete")
def _protect_quality_policy_check_spec_mutation(
    _mapper: object,
    connection: Connection,
    target: QualityPolicyCheckSpecModel,
) -> None:
    _require_draft_quality_policy(connection, target)


@event.listens_for(AssetCheckResultModel, "before_update")
@event.listens_for(AssetCheckResultModel, "before_delete")
def _protect_asset_check_result_fact(
    _mapper: object,
    _connection: object,
    _target: AssetCheckResultModel,
) -> None:
    raise ImmutableAssetCheckResultError("AssetCheckResult 是不可变事实；重检必须追加新结果。")


@event.listens_for(QualityIssueModel, "before_update")
def _protect_quality_issue_update(
    _mapper: object,
    connection: Connection,
    target: QualityIssueModel,
) -> None:
    state = inspect(target)
    changed = {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }
    if not changed:
        return
    immutable_identity = {
        "id",
        "data_asset_id",
        "data_contract_id",
        "created_by",
        "created_at",
    }
    if changed & immutable_identity:
        raise QualityIssueMutationError("QualityIssue 的资产、契约和创建证据不可修改。")
    old_status = connection.execute(
        select(QualityIssueModel.status).where(QualityIssueModel.id == target.id)
    ).scalar_one()
    new_status = target.status
    same_status_fields = {
        "open": {"title", "description", "updated_at", "lock_version"},
        "acknowledged": {
            "title",
            "description",
            "owner",
            "updated_at",
            "lock_version",
        },
    }
    if old_status == new_status:
        allowed = same_status_fields.get(old_status)
        if allowed is not None and not changed - allowed:
            return
        raise QualityIssueMutationError(
            "resolved/waived QualityIssue 不可静默改写；请通过显式 reopen 转移。"
        )
    transition_fields = {
        ("open", "acknowledged"): {
            "status",
            "owner",
            "acknowledged_at",
            "updated_at",
            "lock_version",
        },
        ("open", "resolved"): {
            "status",
            "owner",
            "resolution",
            "resolved_at",
            "updated_at",
            "lock_version",
        },
        ("acknowledged", "resolved"): {
            "status",
            "owner",
            "resolution",
            "resolved_at",
            "updated_at",
            "lock_version",
        },
        ("open", "waived"): {
            "status",
            "owner",
            "resolution",
            "approved_by",
            "applicable_purposes",
            "waiver_expires_at",
            "waived_at",
            "updated_at",
            "lock_version",
        },
        ("acknowledged", "waived"): {
            "status",
            "owner",
            "resolution",
            "approved_by",
            "applicable_purposes",
            "waiver_expires_at",
            "waived_at",
            "updated_at",
            "lock_version",
        },
        ("resolved", "open"): {
            "status",
            "owner",
            "resolution",
            "resolved_at",
            "updated_at",
            "lock_version",
        },
        ("waived", "open"): {
            "status",
            "owner",
            "resolution",
            "approved_by",
            "applicable_purposes",
            "waiver_expires_at",
            "waived_at",
            "updated_at",
            "lock_version",
        },
    }
    allowed = transition_fields.get((old_status, new_status))
    if allowed is None or changed - allowed:
        raise QualityIssueMutationError(
            f"QualityIssue 不允许从 {old_status} 转移到 {new_status} 并改写未授权字段。"
        )


@event.listens_for(QualityIssueModel, "before_delete")
def _protect_quality_issue_delete(
    _mapper: object,
    _connection: object,
    _target: QualityIssueModel,
) -> None:
    raise QualityIssueMutationError("QualityIssue 是审计工作项，不可删除。")


def _require_mutable_quality_issue(
    connection: Connection,
    target: QualityIssueResultLinkModel,
) -> None:
    status = connection.execute(
        select(QualityIssueModel.status).where(QualityIssueModel.id == target.quality_issue_id)
    ).scalar_one_or_none()
    if status is not None and status not in {"open", "acknowledged"}:
        raise QualityIssueMutationError("resolved/waived QualityIssue 不可修改关联的检查结果。")


@event.listens_for(QualityIssueResultLinkModel, "before_insert")
@event.listens_for(QualityIssueResultLinkModel, "before_delete")
def _protect_quality_issue_result_link_mutation(
    _mapper: object,
    connection: Connection,
    target: QualityIssueResultLinkModel,
) -> None:
    _require_mutable_quality_issue(connection, target)


@event.listens_for(QualityIssueResultLinkModel, "before_update")
def _protect_quality_issue_result_link_update(
    _mapper: object,
    _connection: object,
    _target: QualityIssueResultLinkModel,
) -> None:
    raise QualityIssueMutationError("QualityIssueResultLink 的证据引用不可原地修改。")
