"""原始正文可恢复写入协议的 SQLAlchemy 模型。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.data.database import DATA_PLATFORM_SCHEMA, DataPlatformBase


class RawObjectWriteIntentModel(DataPlatformBase):
    __tablename__ = "raw_object_write_intents"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_raw_object_write_intents_idempotency"),
        UniqueConstraint("extraction_event_id", name="uq_raw_object_write_intents_event"),
        CheckConstraint(
            "status IN ('staged', 'object_committed', 'reclaiming', 'finalized', 'reclaimed')",
            name="status",
        ),
        CheckConstraint("byte_size >= 0", name="byte_size_non_negative"),
        CheckConstraint("lock_version >= 1", name="lock_version_positive"),
        CheckConstraint("reclaim_after > created_at", name="reclaim_time_order"),
        CheckConstraint("updated_at >= created_at", name="updated_time_order"),
        CheckConstraint(
            "(status = 'staged' AND raw_object_id IS NULL "
            "AND object_committed_at IS NULL AND finalized_at IS NULL "
            "AND reclaimed_at IS NULL) OR "
            "(status = 'object_committed' AND raw_object_id IS NULL "
            "AND object_committed_at IS NOT NULL AND finalized_at IS NULL "
            "AND reclaimed_at IS NULL) OR "
            "(status = 'finalized' AND raw_object_id IS NOT NULL "
            "AND object_committed_at IS NOT NULL AND finalized_at IS NOT NULL "
            "AND reclaimed_at IS NULL) OR "
            "(status = 'reclaiming' AND raw_object_id IS NULL "
            "AND finalized_at IS NULL AND reclaimed_at IS NULL) OR "
            "(status = 'reclaimed' AND raw_object_id IS NULL "
            "AND finalized_at IS NULL AND reclaimed_at IS NOT NULL)",
            name="state_evidence",
        ),
        Index(
            "ix_raw_object_write_intents_reclaim",
            "status",
            "reclaim_after",
            "id",
        ),
        ForeignKeyConstraint(
            ["run_partition_id", "run_id"],
            [
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.id",
                f"{DATA_PLATFORM_SCHEMA}.run_partitions.run_id",
            ],
            name="fk_raw_object_write_intents_partition_run",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(500), nullable=False)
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
    extraction_event_id: Mapped[str] = mapped_column(String(36), nullable=False)
    staging_key: Mapped[str] = mapped_column(String(500), nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    object_uri: Mapped[str] = mapped_column(String(2000), nullable=False)
    sha256: Mapped[str] = mapped_column(String(71), nullable=False)
    media_type: Mapped[str] = mapped_column(String(255), nullable=False)
    content_encoding: Mapped[str] = mapped_column(String(40), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    retention_class: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    raw_object_id: Mapped[str | None] = mapped_column(
        ForeignKey(f"{DATA_PLATFORM_SCHEMA}.raw_objects.id", ondelete="RESTRICT"),
    )
    object_committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reclaimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reclaim_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lock_version: Mapped[int] = mapped_column(Integer, nullable=False)
