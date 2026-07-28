from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


class DataProductSpec(Base):
    __tablename__ = "data_product_specs"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_data_product_specs_code_version"),
        Index("ix_data_product_specs_code_status", "code", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    owner: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    market: Mapped[str | None] = mapped_column(String(40))
    frequency: Mapped[str | None] = mapped_column(String(40))
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    schema_definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    primary_key: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    entity_keys: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    time_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    retention_policy: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    quality_policy: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class DataSourcePolicyVersion(Base):
    __tablename__ = "data_source_policy_versions"
    __table_args__ = (
        UniqueConstraint(
            "product_code", "version", name="uq_data_source_policy_versions_product_version"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_code: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    provider_order: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    failure_policy: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class DataPipelineRun(Base):
    __tablename__ = "data_pipeline_runs"
    __table_args__ = (
        UniqueConstraint(
            "product_code", "idempotency_key", name="uq_data_pipeline_runs_product_idempotency"
        ),
        Index("ix_data_pipeline_runs_product_created", "product_code", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_code: Mapped[str] = mapped_column(String(120), nullable=False)
    product_spec_id: Mapped[str] = mapped_column(
        ForeignKey("data_product_specs.id", ondelete="RESTRICT"), nullable=False
    )
    source_policy_id: Mapped[str | None] = mapped_column(
        ForeignKey("data_source_policy_versions.id", ondelete="RESTRICT")
    )
    job_run_id: Mapped[str] = mapped_column(
        ForeignKey("job_runs.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    requested_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    release_alias: Mapped[str | None] = mapped_column(String(80))
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china, onupdate=now_china
    )


class DataPipelineStepRun(Base):
    __tablename__ = "data_pipeline_step_runs"
    __table_args__ = (
        UniqueConstraint(
            "pipeline_run_id",
            "step_code",
            "attempt",
            name="uq_data_pipeline_step_runs_run_step_attempt",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    pipeline_run_id: Mapped[str] = mapped_column(
        ForeignKey("data_pipeline_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    step_code: Mapped[str] = mapped_column(String(80), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    input_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class DataRawObject(Base):
    __tablename__ = "data_raw_objects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    pipeline_run_id: Mapped[str] = mapped_column(
        ForeignKey("data_pipeline_runs.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(40), nullable=False)
    bucket: Mapped[str] = mapped_column(String(160), nullable=False)
    media_type: Mapped[str] = mapped_column(String(120), nullable=False)
    content_encoding: Mapped[str | None] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    row_count: Mapped[int | None] = mapped_column(Integer)
    request_summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class CanonicalPartition(Base):
    __tablename__ = "canonical_partitions"
    __table_args__ = (
        UniqueConstraint(
            "product_code", "object_key", name="uq_canonical_partitions_product_object"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    pipeline_run_id: Mapped[str] = mapped_column(
        ForeignKey("data_pipeline_runs.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    product_code: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    partition_key: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(40), nullable=False)
    bucket: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    schema_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_start: Mapped[date | None] = mapped_column(Date)
    effective_end: Mapped[date | None] = mapped_column(Date)
    known_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    known_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class CanonicalPartitionInput(Base):
    __tablename__ = "canonical_partition_inputs"
    __table_args__ = (
        UniqueConstraint(
            "partition_id",
            "raw_object_id",
            name="uq_canonical_partition_inputs_pair",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    partition_id: Mapped[str] = mapped_column(
        ForeignKey("canonical_partitions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    raw_object_id: Mapped[str] = mapped_column(
        ForeignKey("data_raw_objects.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)


class DataQualityCheckResult(Base):
    __tablename__ = "data_quality_check_results"
    __table_args__ = (
        UniqueConstraint(
            "pipeline_run_id",
            "check_code",
            name="uq_data_quality_check_results_run_check",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    pipeline_run_id: Mapped[str] = mapped_column(
        ForeignKey("data_pipeline_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    partition_id: Mapped[str | None] = mapped_column(
        ForeignKey("canonical_partitions.id", ondelete="CASCADE"), index=True
    )
    check_code: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class DatasetSnapshot(Base):
    __tablename__ = "dataset_snapshots"
    __table_args__ = (Index("ix_dataset_snapshots_product_created", "product_code", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_code: Mapped[str] = mapped_column(String(120), nullable=False)
    product_spec_id: Mapped[str] = mapped_column(
        ForeignKey("data_product_specs.id", ondelete="RESTRICT"), nullable=False
    )
    source_policy_id: Mapped[str | None] = mapped_column(
        ForeignKey("data_source_policy_versions.id", ondelete="RESTRICT")
    )
    pipeline_run_id: Mapped[str] = mapped_column(
        ForeignKey("data_pipeline_runs.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    quality_status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    manifest_object_key: Mapped[str] = mapped_column(String(500), unique=True, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_start: Mapped[date | None] = mapped_column(Date)
    effective_end: Mapped[date | None] = mapped_column(Date)
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class DatasetSnapshotPartition(Base):
    __tablename__ = "dataset_snapshot_partitions"
    __table_args__ = (
        UniqueConstraint("snapshot_id", "partition_id", name="uq_dataset_snapshot_partitions_pair"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("dataset_snapshots.id", ondelete="CASCADE"), index=True, nullable=False
    )
    partition_id: Mapped[str] = mapped_column(
        ForeignKey("canonical_partitions.id", ondelete="RESTRICT"), index=True, nullable=False
    )


class DatasetRelease(Base):
    __tablename__ = "dataset_releases"
    __table_args__ = (
        UniqueConstraint(
            "product_code", "alias", "generation", name="uq_dataset_releases_alias_generation"
        ),
        Index("ix_dataset_releases_product_alias_created", "product_code", "alias", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    product_code: Mapped[str] = mapped_column(String(120), nullable=False)
    alias: Mapped[str] = mapped_column(String(80), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_id: Mapped[str] = mapped_column(
        ForeignKey("dataset_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    released_by_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class DataOutboxEvent(Base):
    __tablename__ = "data_outbox_events"
    __table_args__ = (
        CheckConstraint("attempt_count >= 0", name="ck_data_outbox_events_attempt_count"),
        Index("ix_data_outbox_events_status_available", "status", "available_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china, onupdate=now_china
    )
