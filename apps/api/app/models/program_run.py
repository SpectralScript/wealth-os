"""OS 自有 ProgramRun 聚合存储，attempt 随聚合快照原子持久化。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ProgramRunRecord(Base):
    __tablename__ = "program_runs"
    __table_args__ = (
        UniqueConstraint("owner_user_id", "idempotency_key", name="uq_program_runs_owner_key"),
        Index("ix_program_runs_owner_created_id", "owner_user_id", "created_at", "id"),
        CheckConstraint(
            "status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','CANCELLED')",
            name="ck_program_runs_status",
        ),
        CheckConstraint("lock_version >= 1", name="ck_program_runs_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    lock_version: Mapped[int] = mapped_column(Integer, nullable=False)
    input_json: Mapped[str] = mapped_column(Text, nullable=False)
    environment_json: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    delivery_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    result_projection: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    persist_result: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    result_reference: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    recovery_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    projection_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    attempt_number: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )


Index(
    "ix_program_runs_owner_domain_ref_id",
    ProgramRunRecord.owner_user_id,
    ProgramRunRecord.snapshot["domain_run_ref"].as_string(),
    ProgramRunRecord.id,
)
