from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.auth import User


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class DataProviderHealth(Base):
    __tablename__ = "data_provider_health"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    provider_code: Mapped[str] = mapped_column(
        String(80),
        unique=True,
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    message: Mapped[str | None] = mapped_column(Text)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_reason: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class DataSourceSelection(Base):
    __tablename__ = "data_source_selections"
    __table_args__ = (
        UniqueConstraint(
            "dataset",
            "market",
            "provider_code",
            name="uq_data_source_selection_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    dataset: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    market: Mapped[str | None] = mapped_column(String(40), index=True)
    provider_code: Mapped[str] = mapped_column(
        ForeignKey("data_providers.code"),
        index=True,
        nullable=False,
    )
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(40), default="primary", nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class DataJob(Base):
    __tablename__ = "data_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_code: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    dataset: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    market: Mapped[str | None] = mapped_column(String(40), index=True)
    symbols: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    job_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    records_fetched: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    records_inserted: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    records_updated: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    records_failed: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    params: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    lineage: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )

    lineage_events: Mapped[list[DataLineageEvent]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )
    raw_snapshots: Mapped[list[DataRawSnapshot]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )


class DataRawSnapshot(Base):
    __tablename__ = "data_raw_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str | None] = mapped_column(
        ForeignKey("data_jobs.id", ondelete="SET NULL"),
        index=True,
    )
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    api_name: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    dataset: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    params: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    fields: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    row_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )

    job: Mapped[DataJob | None] = relationship(back_populates="raw_snapshots")


class DataItemRecord(Base):
    __tablename__ = "data_item_records"
    __table_args__ = (
        UniqueConstraint(
            "data_item_code",
            "provider_code",
            "key_hash",
            name="uq_data_item_record_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    data_item_code: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    provider_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    record_key: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    key_hash: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    values: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    lineage: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    source_hash: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class DataQualityIssue(Base):
    __tablename__ = "data_quality_issues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    dataset: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    provider_code: Mapped[str | None] = mapped_column(String(80), index=True)
    market: Mapped[str | None] = mapped_column(String(40), index=True)
    symbol: Mapped[str | None] = mapped_column(String(40), index=True)
    issue_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, default="OPEN", nullable=False)
    resolved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )

    resolver: Mapped[User | None] = relationship()


class DataLineageEvent(Base):
    __tablename__ = "data_lineage_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str | None] = mapped_column(
        ForeignKey("data_jobs.id", ondelete="SET NULL"),
        index=True,
    )
    dataset: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    source_provider: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    source_ref: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    target_table: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    target_ref: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    transform_version: Mapped[str] = mapped_column(String(120), nullable=False)
    input_hash: Mapped[str | None] = mapped_column(String(160))
    output_hash: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )

    job: Mapped[DataJob | None] = relationship(back_populates="lineage_events")
