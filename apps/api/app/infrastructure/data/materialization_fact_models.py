"""提取、内容寻址与 canonical 物化事实的隔离 SQLAlchemy 模型。"""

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
from sqlalchemy.orm import Mapped, mapped_column, validates
from sqlalchemy.orm.state import InstanceState

from app.domain.data import (
    ConnectorCode,
    ContentHash,
    DefinitionCode,
    PartitionKey,
    RawRetentionClass,
)
from app.domain.data.configuration import freeze_non_secret_json
from app.domain.data.materialization_facts import _validate_object_uri
from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase
from app.infrastructure.data.orchestration_models import (
    DataTaskRunModel,
    RunPartitionModel,
)


class ImmutableRawObjectError(ValueError):
    """试图改写或删除内容寻址 RawObject。"""


class ImmutableExtractionEventError(ValueError):
    """试图改写或删除 ExtractionEvent。"""


class ImmutableCanonicalPartitionError(ValueError):
    """试图改写或删除 CanonicalPartition。"""


class ImmutableSourceReplicaCoverageError(ValueError):
    """试图改写或删除 L1 覆盖证据。"""


class ImmutableStandardDataCoverageError(ValueError):
    """试图改写或删除 L2 覆盖证据。"""


class AssetMaterializationMutationError(ValueError):
    """试图改写物化冻结上下文或绕过状态机。"""


class MaterializationFactReferenceError(ValueError):
    """提取或 canonical 事实未引用同一 Run 的正确任务与分区。"""


def _new_id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _freeze_json(value: object, *, field_name: str) -> None:
    freeze_non_secret_json({"value": value}, field=field_name)


class RawObjectModel(DataPlatformBase):
    __tablename__ = "raw_objects"
    __table_args__ = (
        UniqueConstraint(
            "sha256",
            "media_type",
            "content_encoding",
            "retention_class",
        ),
        CheckConstraint("byte_size >= 0", name="byte_size_non_negative"),
        CheckConstraint(
            "retention_class IN ('transient', 'standard', 'regulated', 'archive')",
            name="retention_class",
        ),
        CheckConstraint(
            "retention_until IS NULL OR retention_until > created_at",
            name="retention_time_order",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    sha256: Mapped[str] = mapped_column(String(71), nullable=False)
    uri: Mapped[str] = mapped_column(String(2000), nullable=False)
    media_type: Mapped[str] = mapped_column(String(255), nullable=False)
    content_encoding: Mapped[str] = mapped_column(String(40), nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    retention_class: Mapped[str] = mapped_column(String(24), nullable=False)
    schema_fingerprint: Mapped[str | None] = mapped_column(String(71))
    encryption_key_ref: Mapped[str | None] = mapped_column(String(500))
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    legal_hold: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )

    @validates("sha256", "schema_fingerprint")
    def _validate_hash(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            ContentHash(value)
        return value

    @validates("retention_class")
    def _validate_retention_class(self, _key: str, value: str) -> str:
        RawRetentionClass(value)
        return value

    @validates("uri")
    def _validate_uri(self, _key: str, value: str) -> str:
        _validate_object_uri(value, field_name="raw_object.uri")
        return value


class ExtractionEventModel(DataPlatformBase):
    __tablename__ = "extraction_events"
    __table_args__ = (
        UniqueConstraint("task_run_id", "event_sequence"),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_extraction_events_partition_run",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_extraction_events_source_stream",
            ondelete="RESTRICT",
        ),
        CheckConstraint("event_sequence >= 1", name="event_sequence_positive"),
        CheckConstraint(
            "result IN ('succeeded', 'failed')",
            name="result",
        ),
        CheckConstraint(
            "completeness IN ('complete', 'partial', 'empty', 'unknown')",
            name="completeness",
        ),
        CheckConstraint("row_count IS NULL OR row_count >= 0", name="row_count_non_negative"),
        CheckConstraint("responded_at >= requested_at", name="response_time_order"),
        CheckConstraint("created_at >= responded_at", name="created_time_order"),
        CheckConstraint("connector_revision >= 1", name="connector_revision_positive"),
        CheckConstraint(
            "(result = 'succeeded' AND error_code IS NULL AND completeness <> 'unknown') "
            "OR (result = 'failed' AND error_code IS NOT NULL "
            "AND completeness = 'unknown')",
            name="result_evidence",
        ),
        CheckConstraint(
            "completeness <> 'empty' OR row_count IS NULL OR row_count = 0",
            name="empty_row_count",
        ),
        Index("ix_extraction_events_source_time", "source_stream_id", "requested_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.data_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    task_run_id: Mapped[str] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.data_task_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    run_partition_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    event_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    source_id: Mapped[str] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.data_sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_stream_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    raw_object_id: Mapped[str | None] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.raw_objects.id", ondelete="RESTRICT"),
        index=True,
    )
    request_fingerprint: Mapped[str] = mapped_column(String(71), nullable=False, index=True)
    request_summary: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    source_request_id: Mapped[str | None] = mapped_column(String(256))
    page_cursor: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    protocol_status: Mapped[str | None] = mapped_column(String(64))
    completeness: Mapped[str] = mapped_column(String(24), nullable=False)
    row_count: Mapped[int | None] = mapped_column(Integer)
    quota_evidence: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    rate_limit_evidence: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    result: Mapped[str] = mapped_column(String(24), nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(40))
    connector_code: Mapped[str] = mapped_column(String(128), nullable=False)
    connector_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates(
        "request_summary",
        "page_cursor",
        "quota_evidence",
        "rate_limit_evidence",
    )
    def _validate_json(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"extraction_event.{key}")
        return value

    @validates("request_fingerprint")
    def _validate_request_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("connector_code")
    def _validate_connector_code(self, _key: str, value: str) -> str:
        ConnectorCode(value)
        return value


class AssetMaterializationModel(DataPlatformBase):
    __tablename__ = "asset_materializations"
    __table_args__ = (
        UniqueConstraint(
            "id",
            "run_id",
            "data_asset_id",
            "data_contract_id",
            "quality_policy_version_id",
        ),
        UniqueConstraint("run_id", "materialization_definition_id"),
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
            name="fk_asset_materializations_run_context",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_asset_materializations_definition_contract",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('pending', 'writing', 'validating', 'committed', "
            "'quarantined', 'failed', 'cancelled')",
            name="status",
        ),
        CheckConstraint(
            "row_count >= 0 AND byte_count >= 0 AND file_count >= 0",
            name="counts_non_negative",
        ),
        CheckConstraint(
            "(partition_manifest_uri IS NULL AND partition_manifest_hash IS NULL) "
            "OR (partition_manifest_uri IS NOT NULL AND partition_manifest_hash IS NOT NULL)",
            name="manifest_pair",
        ),
        CheckConstraint(
            "status NOT IN ('validating', 'committed', 'quarantined') "
            "OR (coverage IS NOT NULL AND partition_manifest_hash IS NOT NULL "
            "AND schema_hash IS NOT NULL AND input_hash IS NOT NULL "
            "AND file_count > 0 AND byte_count > 0)",
            name="output_evidence",
        ),
        CheckConstraint(
            "(status IN ('committed', 'quarantined', 'failed', 'cancelled') "
            "AND finalized_at IS NOT NULL) "
            "OR (status IN ('pending', 'writing', 'validating') "
            "AND finalized_at IS NULL)",
            name="finalized_status",
        ),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    quality_policy_version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )
    coverage: Mapped[dict[str, object] | None] = mapped_column(JSON)
    partition_manifest_uri: Mapped[str | None] = mapped_column(String(2000))
    partition_manifest_hash: Mapped[str | None] = mapped_column(String(71))
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    byte_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    schema_hash: Mapped[str | None] = mapped_column(String(71))
    input_hash: Mapped[str | None] = mapped_column(String(71))
    final_check_summary: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lock_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default=text("1"),
    )
    __mapper_args__ = {"version_id_col": lock_version}

    @validates("coverage")
    def _validate_coverage(
        self,
        _key: str,
        value: dict[str, object] | None,
    ) -> dict[str, object] | None:
        if value is not None:
            _freeze_json(value, field_name="asset_materialization.coverage")
        return value

    @validates("final_check_summary")
    def _validate_summary(
        self,
        _key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(
            value,
            field="asset_materialization.final_check_summary",
        )
        return value

    @validates("partition_manifest_hash", "schema_hash", "input_hash")
    def _validate_hash(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            ContentHash(value)
        return value

    @validates("partition_manifest_uri")
    def _validate_manifest_uri(self, _key: str, value: str | None) -> str | None:
        if value is not None:
            _validate_object_uri(value, field_name="asset_materialization.manifest_uri")
        return value


class CanonicalPartitionModel(DataPlatformBase):
    __tablename__ = "canonical_partitions"
    __table_args__ = (
        UniqueConstraint(
            "data_contract_id",
            "materialization_definition_id",
            "input_hash",
            "partition_key_hash",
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
            name="fk_canonical_partitions_materialization_context",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_canonical_partitions_run_partition",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["materialization_definition_id", "data_contract_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.id",
                f"{DATA_PLATFORM_SCHEMA}.materialization_definitions.data_contract_id",
            ],
            name="fk_canonical_partitions_definition_contract",
            ondelete="RESTRICT",
        ),
        CheckConstraint("data_contract_version >= 1", name="contract_version_positive"),
        CheckConstraint("materialization_version >= 1", name="definition_version_positive"),
        CheckConstraint("json_array_length(inputs) > 0", name="inputs_non_empty"),
        CheckConstraint("row_count >= 0", name="row_count_non_negative"),
        CheckConstraint("byte_size > 0", name="byte_size_positive"),
        CheckConstraint("effective_end > effective_start", name="effective_time_order"),
        CheckConstraint("known_end > known_start", name="known_time_order"),
        CheckConstraint("ingested_end > ingested_start", name="ingested_time_order"),
        Index(
            "ix_canonical_partitions_asset_partition",
            "data_asset_id",
            "partition_key_hash",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    asset_materialization_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    run_partition_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_by_task_run_id: Mapped[str] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.data_task_runs.id", ondelete="RESTRICT"),
        nullable=False,
    )
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    quality_policy_version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_version: Mapped[int] = mapped_column(Integer, nullable=False)
    data_contract_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    materialization_definition_id: Mapped[str] = mapped_column(String(36), nullable=False)
    materialization_code: Mapped[str] = mapped_column(String(128), nullable=False)
    materialization_version: Mapped[int] = mapped_column(Integer, nullable=False)
    materialization_definition_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    transform_code_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    inputs: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    partition_key: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)
    partition_key_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    coverage: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    coverage_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    statistics: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    arrow_schema_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    object_uri: Mapped[str] = mapped_column(String(2000), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    known_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    known_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_provenance: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    quality_summary: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates(
        "data_contract_hash",
        "materialization_definition_hash",
        "transform_code_hash",
        "input_hash",
        "partition_key_hash",
        "coverage_hash",
        "arrow_schema_hash",
        "file_hash",
    )
    def _validate_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value

    @validates("materialization_code")
    def _validate_definition_code(self, _key: str, value: str) -> str:
        DefinitionCode(value)
        return value

    @validates("partition_key")
    def _validate_partition_key(
        self,
        _key: str,
        value: dict[str, str],
    ) -> dict[str, str]:
        PartitionKey(value)
        return value

    @validates("inputs", "source_provenance")
    def _validate_json_list(
        self,
        key: str,
        value: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        _freeze_json(value, field_name=f"canonical_partition.{key}")
        return value

    @validates("coverage", "statistics", "quality_summary")
    def _validate_json_object(
        self,
        key: str,
        value: dict[str, object],
    ) -> dict[str, object]:
        freeze_non_secret_json(value, field=f"canonical_partition.{key}")
        return value

    @validates("object_uri")
    def _validate_uri(self, _key: str, value: str) -> str:
        _validate_object_uri(value, field_name="canonical_partition.object_uri")
        return value


class SourceReplicaCoverageEvidenceModel(DataPlatformBase):
    __tablename__ = "source_replica_coverage_evidence"
    __table_args__ = (
        UniqueConstraint(
            "run_partition_id",
            "materialization_fingerprint",
            name="uq_source_replica_coverage_identity",
        ),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_source_replica_coverage_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["source_stream_id", "source_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.source_streams.id",
                f"{DATA_PLATFORM_SCHEMA}.source_streams.source_id",
            ],
            name="fk_source_replica_coverage_stream",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_source_replica_coverage_run_partition",
            ondelete="RESTRICT",
        ),
        CheckConstraint("status IN ('complete', 'complete_empty')", name="status"),
        CheckConstraint("row_count >= 0", name="row_count_non_negative"),
        CheckConstraint("fresh_until > recorded_at", name="fresh_time_order"),
        CheckConstraint(
            "(status = 'complete' AND row_count > 0 AND canonical_partition_id IS NOT NULL) "
            "OR (status = 'complete_empty' AND row_count = 0 "
            "AND canonical_partition_id IS NULL)",
            name="result_consistency",
        ),
        Index(
            "ix_source_replica_coverage_reusable",
            "data_asset_id",
            "data_contract_id",
            "source_stream_id",
            "materialization_fingerprint",
            "scope_hash",
            "fresh_until",
        ),
        Index(
            "ix_source_replica_coverage_asset_recorded",
            "data_asset_id",
            "recorded_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    source_stream_id: Mapped[str] = mapped_column(String(36), nullable=False)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    run_partition_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    scope_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    materialization_fingerprint: Mapped[str] = mapped_column(String(71), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    canonical_partition_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.canonical_partitions.id",
            ondelete="RESTRICT",
        ),
        index=True,
    )
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    observed_watermark: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fresh_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates("scope")
    def _validate_scope(self, _key: str, value: dict[str, object]) -> dict[str, object]:
        freeze_non_secret_json(value, field="source_replica_coverage.scope")
        return value

    @validates("scope_hash", "materialization_fingerprint")
    def _validate_content_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value


class StandardDataCoverageEvidenceModel(DataPlatformBase):
    __tablename__ = "standard_data_coverage_evidence"
    __table_args__ = (
        UniqueConstraint(
            "run_partition_id",
            "materialization_fingerprint",
            name="uq_standard_data_coverage_identity",
        ),
        ForeignKeyConstraint(
            ["data_contract_id", "data_asset_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.id",
                f"{DATA_PLATFORM_SCHEMA}.data_contracts.data_asset_id",
            ],
            name="fk_standard_data_coverage_contract",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_standard_data_coverage_run_partition",
            ondelete="RESTRICT",
        ),
        CheckConstraint("json_array_length(input_snapshot_refs) > 0", name="inputs_non_empty"),
        CheckConstraint("status IN ('complete', 'complete_empty')", name="status"),
        CheckConstraint("row_count >= 0", name="row_count_non_negative"),
        CheckConstraint("fresh_until > recorded_at", name="fresh_time_order"),
        CheckConstraint(
            "(status = 'complete' AND row_count > 0 AND canonical_partition_id IS NOT NULL) "
            "OR (status = 'complete_empty' AND row_count = 0 "
            "AND canonical_partition_id IS NULL)",
            name="result_consistency",
        ),
        Index(
            "ix_standard_data_coverage_reusable",
            "data_asset_id",
            "data_contract_id",
            "input_snapshot_hash",
            "materialization_fingerprint",
            "scope_hash",
            "fresh_until",
        ),
        Index(
            "ix_standard_data_coverage_asset_recorded",
            "data_asset_id",
            "recorded_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    data_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_contract_id: Mapped[str] = mapped_column(String(36), nullable=False)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    run_partition_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    scope: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    scope_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    scope_identity_hash: Mapped[str | None] = mapped_column(String(71))
    range_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    range_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    input_snapshot_refs: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    input_snapshot_hash: Mapped[str] = mapped_column(String(71), nullable=False)
    materialization_fingerprint: Mapped[str] = mapped_column(String(71), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    canonical_partition_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            f"{DATA_PLATFORM_SCHEMA}.canonical_partitions.id",
            ondelete="RESTRICT",
        ),
        index=True,
    )
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    observed_watermark: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fresh_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    @validates("scope")
    def _validate_scope(self, _key: str, value: dict[str, object]) -> dict[str, object]:
        freeze_non_secret_json(value, field="standard_data_coverage.scope")
        return value

    @validates("input_snapshot_refs")
    def _validate_input_refs(
        self,
        _key: str,
        value: list[dict[str, object]],
    ) -> list[dict[str, object]]:
        _freeze_json(value, field_name="standard_data_coverage.input_snapshot_refs")
        return value

    @validates("scope_hash", "input_snapshot_hash", "materialization_fingerprint")
    def _validate_content_hash(self, _key: str, value: str) -> str:
        ContentHash(value)
        return value


def _changed_columns(target: object) -> set[str]:
    state = cast(InstanceState[object], inspect(target))
    return {
        attribute.key
        for attribute in state.mapper.column_attrs
        if state.attrs[attribute.key].history.has_changes()
    }


def _reject_immutable_update(
    _mapper: object,
    _connection: object,
    target: object,
) -> None:
    if isinstance(target, RawObjectModel):
        error: type[ValueError] = ImmutableRawObjectError
    elif isinstance(target, ExtractionEventModel):
        error = ImmutableExtractionEventError
    elif isinstance(target, SourceReplicaCoverageEvidenceModel):
        error = ImmutableSourceReplicaCoverageError
    elif isinstance(target, StandardDataCoverageEvidenceModel):
        error = ImmutableStandardDataCoverageError
    else:
        error = ImmutableCanonicalPartitionError
    raise error(f"{type(target).__name__} 是不可变事实，不能更新。")


def _reject_immutable_delete(
    _mapper: object,
    _connection: object,
    target: object,
) -> None:
    _reject_immutable_update(_mapper, _connection, target)


for _immutable_model in (
    RawObjectModel,
    ExtractionEventModel,
    CanonicalPartitionModel,
    SourceReplicaCoverageEvidenceModel,
    StandardDataCoverageEvidenceModel,
):
    event.listen(_immutable_model, "before_update", _reject_immutable_update)
    event.listen(_immutable_model, "before_delete", _reject_immutable_delete)


@event.listens_for(ExtractionEventModel, "before_insert")
def _validate_extraction_context(
    _mapper: object,
    connection: Connection,
    target: ExtractionEventModel,
) -> None:
    task_kind = connection.execute(
        select(DataTaskRunModel.task_kind).where(
            DataTaskRunModel.id == target.task_run_id,
            DataTaskRunModel.run_id == target.run_id,
        )
    ).scalar_one_or_none()
    partition_source = connection.execute(
        select(RunPartitionModel.source_id, RunPartitionModel.source_stream_id).where(
            RunPartitionModel.id == target.run_partition_id,
            RunPartitionModel.run_id == target.run_id,
        )
    ).one_or_none()
    if (
        task_kind not in {"extract_raw", "commit_raw"}
        or partition_source is None
        or partition_source.source_id != target.source_id
        or partition_source.source_stream_id != target.source_stream_id
    ):
        raise MaterializationFactReferenceError(
            "ExtractionEvent 必须引用同一 Run 的提取任务和已解析来源分区。"
        )


@event.listens_for(CanonicalPartitionModel, "before_insert")
def _validate_canonical_context(
    _mapper: object,
    connection: Connection,
    target: CanonicalPartitionModel,
) -> None:
    task_kind = connection.execute(
        select(DataTaskRunModel.task_kind).where(
            DataTaskRunModel.id == target.created_by_task_run_id,
            DataTaskRunModel.run_id == target.run_id,
        )
    ).scalar_one_or_none()
    if task_kind not in {"transform", "commit_canonical"}:
        raise MaterializationFactReferenceError(
            "CanonicalPartition 必须引用同一 Run 的转换或 canonical 提交任务。"
        )


_MATERIALIZATION_TRANSITIONS: Mapping[str, frozenset[str]] = {
    "pending": frozenset({"writing", "failed", "cancelled"}),
    "writing": frozenset({"validating", "failed", "cancelled"}),
    "validating": frozenset({"committed", "quarantined", "failed", "cancelled"}),
    "committed": frozenset(),
    "quarantined": frozenset(),
    "failed": frozenset(),
    "cancelled": frozenset(),
}


@event.listens_for(AssetMaterializationModel, "before_update")
def _protect_asset_materialization_update(
    _mapper: object,
    connection: Connection,
    target: AssetMaterializationModel,
) -> None:
    changed = _changed_columns(target)
    if not changed:
        return
    immutable = {
        "id",
        "run_id",
        "data_asset_id",
        "data_contract_id",
        "quality_policy_version_id",
        "materialization_definition_id",
        "created_at",
    }
    if changed & immutable:
        raise AssetMaterializationMutationError("AssetMaterialization 冻结上下文不可修改。")
    old_status = connection.execute(
        select(AssetMaterializationModel.status).where(AssetMaterializationModel.id == target.id)
    ).scalar_one()
    if not _MATERIALIZATION_TRANSITIONS[old_status]:
        raise AssetMaterializationMutationError("终态 AssetMaterialization 不可改写。")
    if target.status == old_status or target.status not in _MATERIALIZATION_TRANSITIONS[old_status]:
        raise AssetMaterializationMutationError(
            f"AssetMaterialization 不允许从 {old_status} 转移到 {target.status}。"
        )
    output_fields = {
        "coverage",
        "partition_manifest_uri",
        "partition_manifest_hash",
        "row_count",
        "byte_count",
        "file_count",
        "schema_hash",
        "input_hash",
    }
    allowed = {"status", "finalized_at", "lock_version", "final_check_summary"}
    if old_status == "writing" and target.status == "validating":
        allowed |= output_fields
    if changed - allowed:
        raise AssetMaterializationMutationError("物化状态更新包含未授权字段。")
    if old_status != "writing" and changed & output_fields:
        raise AssetMaterializationMutationError(
            "canonical 输出证据只能在 writing -> validating 时一次性冻结。"
        )
    if target.status in {"committed", "quarantined"} and not target.final_check_summary:
        raise AssetMaterializationMutationError("质量终态必须冻结 final_check_summary。")


@event.listens_for(AssetMaterializationModel, "before_delete")
def _protect_asset_materialization_delete(
    _mapper: object,
    _connection: object,
    _target: AssetMaterializationModel,
) -> None:
    raise AssetMaterializationMutationError("AssetMaterialization 是审计事实，不可删除。")
