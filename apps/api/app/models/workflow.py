"""已退役 Workflow 产品面的只读迁移来源模型。

运行时 API、service 与 schema 已删除。这里暂时登记历史表结构，只供后续一次性数据
审计和迁移使用；完成校验迁移并具备恢复证据后，应连同源表一起删除。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (
        CheckConstraint(
            "workflow_id IN ('WA-WF-01', 'WA-WF-02', 'WA-WF-03', 'WA-WF-04', "
            "'WA-WF-05', 'WA-WF-06', 'WA-WF-07', 'WA-WF-08', 'WA-WF-09', "
            "'WA-WF-10', 'WA-WF-11')",
            name="ck_workflow_runs_workflow_id",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'WAITING_HUMAN', 'BLOCKED', 'COMPLETED', 'CANCELLED')",
            name="ck_workflow_runs_status",
        ),
        CheckConstraint(
            "execution_mode IN ('AUTOMATED', 'HUMAN_IN_LOOP', 'MANUAL')",
            name="ck_workflow_runs_execution_mode",
        ),
        CheckConstraint(
            "object_status IN ('DRAFT', 'CANDIDATE', 'VALIDATED', 'APPROVED', "
            "'REJECTED', 'SUPERSEDED')",
            name="ck_workflow_runs_object_status",
        ),
        CheckConstraint(
            "result_write_status IN ('NOT_STARTED', 'WRITTEN', 'VERIFIED', 'FAILED')",
            name="ck_workflow_runs_result_write_status",
        ),
        Index("ix_workflow_runs_owner_status_updated", "owner_user_id", "status", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    owner_user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    workflow_id: Mapped[str] = mapped_column(String(8), index=True, nullable=False)
    workflow_name: Mapped[str] = mapped_column(String(80), nullable=False)
    object_type: Mapped[str] = mapped_column(String(80), nullable=False)
    object_id: Mapped[str | None] = mapped_column(String(120), index=True)
    object_title: Mapped[str] = mapped_column(String(200), nullable=False)
    object_status: Mapped[str] = mapped_column(String(24), nullable=False, default="DRAFT")
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="OPEN")
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="HUMAN_IN_LOOP")
    trigger_reason: Mapped[str] = mapped_column(Text, nullable=False)
    expected_outcome: Mapped[str] = mapped_column(Text, nullable=False)
    allowed_scope: Mapped[str] = mapped_column(Text, nullable=False)
    completion_criteria: Mapped[str] = mapped_column(Text, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    input_versions: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False, default=dict)
    unknowns: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    result_location: Mapped[str] = mapped_column(String(500), nullable=False)
    result_object_id: Mapped[str | None] = mapped_column(String(120))
    result_object_version: Mapped[str | None] = mapped_column(String(120))
    result_object_status: Mapped[str | None] = mapped_column(String(24))
    result_write_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="NOT_STARTED"
    )
    result_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_action: Mapped[str] = mapped_column(Text, nullable=False)
    review_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china, onupdate=now_china
    )

    tasks: Mapped[list[WorkflowTask]] = relationship(
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        order_by="WorkflowTask.sequence",
    )
    approvals: Mapped[list[WorkflowApproval]] = relationship(
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        order_by="WorkflowApproval.created_at",
    )
    audit_events: Mapped[list[WorkflowAuditEvent]] = relationship(
        back_populates="workflow_run",
        cascade="all, delete-orphan",
        order_by="WorkflowAuditEvent.occurred_at",
    )


class WorkflowTask(Base):
    __tablename__ = "workflow_tasks"
    __table_args__ = (
        CheckConstraint(
            "execution_mode IN ('AUTOMATED', 'HUMAN_IN_LOOP', 'MANUAL')",
            name="ck_workflow_tasks_execution_mode",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'IN_PROGRESS', 'WAITING_HUMAN', 'BLOCKED', "
            "'COMPLETED', 'CANCELLED')",
            name="ck_workflow_tasks_status",
        ),
        Index("ix_workflow_tasks_run_status_sequence", "workflow_run_id", "status", "sequence"),
        UniqueConstraint(
            "workflow_run_id",
            "sequence",
            name="uq_workflow_tasks_run_sequence",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workflow_run_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    execution_mode: Mapped[str] = mapped_column(String(24), nullable=False)
    planned_actor: Mapped[str] = mapped_column(String(120), nullable=False)
    actual_actor: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), index=True, nullable=False, default="PENDING")
    completion_evidence: Mapped[str | None] = mapped_column(Text)
    output_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china, onupdate=now_china
    )

    workflow_run: Mapped[WorkflowRun] = relationship(back_populates="tasks")


class WorkflowApproval(Base):
    __tablename__ = "workflow_approvals"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('PENDING', 'APPROVED', 'REJECTED', 'REVISION_REQUIRED')",
            name="ck_workflow_approvals_decision",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workflow_run_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[str | None] = mapped_column(
        ForeignKey("workflow_tasks.id", ondelete="SET NULL"), index=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    requested_by: Mapped[str] = mapped_column(String(120), nullable=False)
    approver_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    decision: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    decision_note: Mapped[str | None] = mapped_column(Text)
    conditions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )

    workflow_run: Mapped[WorkflowRun] = relationship(back_populates="approvals")


class WorkflowAuditEvent(Base):
    __tablename__ = "workflow_audit_events"
    __table_args__ = (
        Index("ix_workflow_audit_events_run_occurred", "workflow_run_id", "occurred_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    workflow_run_id: Mapped[str] = mapped_column(
        ForeignKey("workflow_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[str | None] = mapped_column(
        ForeignKey("workflow_tasks.id", ondelete="SET NULL"), index=True
    )
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=now_china
    )

    workflow_run: Mapped[WorkflowRun] = relationship(back_populates="audit_events")
