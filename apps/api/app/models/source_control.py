"""WealthOS 外部数据来源控制面持久化模型。

这些表属于平台业务库，只保存配置、授权引用、启停与审计。来源连接器实现、
数据流、分区、Snapshot 和质量事实均不属于这里。
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import now_china
from app.db.base import Base


def _new_id() -> str:
    return str(uuid4())


class SourceControlConnection(Base):
    """平台对一个 WealthQuant 来源能力的唯一受控绑定。"""

    __tablename__ = "source_control_connections"
    __table_args__ = (
        UniqueConstraint("connector_code", name="uq_source_control_connector"),
        UniqueConstraint("source_key", name="uq_source_control_source_key"),
        CheckConstraint(
            "environment IN ('development', 'test', 'staging', 'production')",
            name="ck_source_control_environment",
        ),
        CheckConstraint(
            "health_status IN ('healthy', 'degraded', 'unhealthy', 'unknown')",
            name="ck_source_control_health_status",
        ),
        CheckConstraint(
            "health_check_interval_seconds BETWEEN 300 AND 604800",
            name="ck_source_control_health_interval",
        ),
        CheckConstraint("lock_version >= 1", name="ck_source_control_lock_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    connector_code: Mapped[str] = mapped_column(String(96), nullable=False)
    connector_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    source_key: Mapped[str] = mapped_column(String(96), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    environment: Mapped[str] = mapped_column(String(24), nullable=False)
    credential_ref: Mapped[str] = mapped_column(String(500), nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    health_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    health_check_interval_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3600
    )
    quota_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    compliance_policy: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str] = mapped_column(String(160), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(160), nullable=False)
    lock_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china, onupdate=now_china
    )


class SourceControlHealthObservation(Base):
    """WealthQuant 探测结果在平台侧的只读运行状态投影。"""

    __tablename__ = "source_control_health_observations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('healthy', 'degraded', 'unhealthy')",
            name="ck_source_control_observation_status",
        ),
        CheckConstraint("latency_ms >= 0", name="ck_source_control_observation_latency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("source_control_connections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    capability_code: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    error_category: Mapped[str | None] = mapped_column(String(32))
    error_code: Mapped[str | None] = mapped_column(String(96))
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SourceControlAuditEvent(Base):
    """不含 secret 的来源控制面变更审计。"""

    __tablename__ = "source_control_audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("source_control_connections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    credential_binding_changed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    actor: Mapped[str] = mapped_column(String(160), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )


class StandardDataImportReceipt(Base):
    """标准数据导入的来源与内容身份，不保存私有文件正文。"""

    __tablename__ = "standard_data_import_receipts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    item_code: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    converter_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("source_control_connections.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_china,
    )


__all__ = (
    "SourceControlAuditEvent",
    "SourceControlConnection",
    "SourceControlHealthObservation",
    "StandardDataImportReceipt",
)
