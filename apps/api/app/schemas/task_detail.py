"""Task/ProgramRun 任务详情的读取 schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.application.task_detail import (
    TaskDetailActionAvailability,
    TaskDetailEvidenceState,
    TaskDetailQuery,
)
from app.domain.program_run import FindingSeverity, LogLevel, ProgramRunStatus
from app.domain.task import (
    TaskPriority,
    TaskStatus,
    TaskTimelineEventType,
    WaitingReasonKind,
)


class TaskDetailContractModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class TaskDetailPathParams(TaskDetailContractModel):
    """HTTP path 预备契约；actor_ref 必须由认证上下文注入。"""

    task_id: str

    def to_application_query(self, *, actor_ref: str) -> TaskDetailQuery:
        return TaskDetailQuery(actor_ref=actor_ref, task_id=self.task_id)


class TaskDetailBusinessObjectRead(TaskDetailContractModel):
    owner: str
    object_type: str
    object_id: str
    version: str | None
    href: str


class TaskDetailActionSummaryRead(TaskDetailContractModel):
    key: str
    label: str
    kind: str
    target: str | None
    availability: TaskDetailActionAvailability

    @model_validator(mode="after")
    def prevent_unavailable_target(self) -> TaskDetailActionSummaryRead:
        if self.availability == "summary_only" and self.target is not None:
            raise ValueError("仅摘要动作不能携带 target。")
        if self.availability == "available" and self.target is None:
            raise ValueError("可用动作必须携带 target。")
        return self


class TaskDetailWaitingReasonRead(TaskDetailContractModel):
    kind: WaitingReasonKind
    code: str
    summary: str
    owner_ref: str
    since: datetime
    expected_resume_at: datetime | None


class TaskDetailTimelineEventRead(TaskDetailContractModel):
    event_id: str
    event_type: TaskTimelineEventType
    actor_ref: str
    message: str
    occurred_at: datetime
    from_status: TaskStatus | None
    to_status: TaskStatus


class TaskDetailInputRead(TaskDetailContractModel):
    position: int
    owner: str | None
    object_type: str | None
    object_id: str | None
    version: str | None
    content_hash: str | None
    evidence_state: TaskDetailEvidenceState
    evidence_summary: str

    @model_validator(mode="after")
    def redact_restricted_input(self) -> TaskDetailInputRead:
        if self.evidence_state == "restricted" and any(
            item is not None
            for item in (
                self.owner,
                self.object_type,
                self.object_id,
                self.version,
                self.content_hash,
            )
        ):
            raise ValueError("受限输入不得暴露稳定引用或 hash。")
        return self


class TaskDetailArtifactRead(TaskDetailContractModel):
    position: int
    artifact_id: str | None
    kind: str
    uri: str | None
    media_type: str | None
    content_hash: str | None
    size_bytes: int | None
    created_at: datetime | None
    verified: bool | None
    evidence_state: TaskDetailEvidenceState
    evidence_summary: str

    @model_validator(mode="after")
    def redact_incomplete_artifact(self) -> TaskDetailArtifactRead:
        if self.evidence_state != "complete" and (
            self.uri is not None or self.content_hash is not None
        ):
            raise ValueError("不完整产物不得暴露 URI 或 hash。")
        return self


class TaskDetailFindingRead(TaskDetailContractModel):
    finding_id: str
    severity: FindingSeverity
    code: str
    summary: str
    evidence_count: int
    evidence_state: TaskDetailEvidenceState
    occurred_at: datetime


class TaskDetailLogEntryRead(TaskDetailContractModel):
    sequence: int
    level: LogLevel
    message: str
    occurred_at: datetime


class TaskDetailLogSummaryRead(TaskDetailContractModel):
    total_count: int
    warning_count: int
    error_count: int
    latest_entries: tuple[TaskDetailLogEntryRead, ...]


class TaskDetailFailureRead(TaskDetailContractModel):
    category: str
    code: str
    summary: str
    retryable: bool
    occurred_at: datetime


class TaskDetailProgramRunRead(TaskDetailContractModel):
    run_id: str
    owner_ref: str
    program_run_status: ProgramRunStatus
    progress_percent: int
    progress_phase: str
    status_summary: str
    current_attempt: int
    max_attempts: int
    inputs: tuple[TaskDetailInputRead, ...]
    artifacts: tuple[TaskDetailArtifactRead, ...]
    findings: tuple[TaskDetailFindingRead, ...]
    log_summary: TaskDetailLogSummaryRead
    failure: TaskDetailFailureRead | None
    actions: tuple[TaskDetailActionSummaryRead, ...]
    evidence_state: TaskDetailEvidenceState
    evidence_summary: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime


class TaskDetailRead(TaskDetailContractModel):
    task_id: str
    title: str
    description: str
    owner_ref: str
    priority: TaskPriority
    task_status: TaskStatus
    business_object: TaskDetailBusinessObjectRead
    source_ref: str
    waiting_reason: TaskDetailWaitingReasonRead | None
    actions: tuple[TaskDetailActionSummaryRead, ...]
    timeline: tuple[TaskDetailTimelineEventRead, ...]
    program_runs: tuple[TaskDetailProgramRunRead, ...]
    due_at: datetime | None
    remind_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def keep_timeline_and_runs_stable(self) -> TaskDetailRead:
        expected_timeline = sorted(
            self.timeline,
            key=lambda item: (-item.occurred_at.timestamp(), item.event_id),
        )
        if list(self.timeline) != expected_timeline:
            raise ValueError("Task 时间线必须按时间倒序、event_id 正序稳定排列。")
        expected_runs = sorted(
            self.program_runs,
            key=lambda item: (-item.updated_at.timestamp(), item.run_id),
        )
        if list(self.program_runs) != expected_runs:
            raise ValueError("ProgramRun 必须按更新时间倒序、run_id 正序稳定排列。")
        return self


__all__ = (
    "TaskDetailActionSummaryRead",
    "TaskDetailArtifactRead",
    "TaskDetailBusinessObjectRead",
    "TaskDetailFailureRead",
    "TaskDetailFindingRead",
    "TaskDetailInputRead",
    "TaskDetailLogEntryRead",
    "TaskDetailLogSummaryRead",
    "TaskDetailPathParams",
    "TaskDetailProgramRunRead",
    "TaskDetailRead",
    "TaskDetailTimelineEventRead",
    "TaskDetailWaitingReasonRead",
)
