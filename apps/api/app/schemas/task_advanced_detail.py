"""Task/ProgramRun 高级运行诊断的读取 schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator

from app.application.task_advanced_detail import (
    TaskAdvancedDetailQuery,
    TaskAdvancedReferenceState,
)
from app.domain.program_run import ProgramAttemptStatus, ProgramRunStatus, RunnerType
from app.domain.task import TaskStatus


class TaskAdvancedDetailContractModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class TaskAdvancedDetailPathParams(TaskAdvancedDetailContractModel):
    """HTTP path 预备契约；actor_ref 必须由认证上下文注入。"""

    task_id: str

    def to_application_query(self, *, actor_ref: str) -> TaskAdvancedDetailQuery:
        return TaskAdvancedDetailQuery(actor_ref=actor_ref, task_id=self.task_id)


class TaskAdvancedRunnerRead(TaskAdvancedDetailContractModel):
    runner_type: RunnerType
    name: str
    version: str


class TaskAdvancedQueueRead(TaskAdvancedDetailContractModel):
    name: str
    priority: int
    scheduled_at: datetime


class TaskAdvancedAttemptFailureRead(TaskAdvancedDetailContractModel):
    category: str
    code: str
    retryable: bool
    occurred_at: datetime


class TaskAdvancedAttemptRead(TaskAdvancedDetailContractModel):
    number: int
    status: ProgramAttemptStatus
    queue: TaskAdvancedQueueRead
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    lease_recorded: bool
    failure: TaskAdvancedAttemptFailureRead | None


class TaskAdvancedCheckpointRead(TaskAdvancedDetailContractModel):
    sequence: int
    content_hash: str
    previous_hash: str | None
    committed_at: datetime


class TaskAdvancedAutomationPlanRead(TaskAdvancedDetailContractModel):
    reference: str | None
    state: TaskAdvancedReferenceState
    summary: str

    @model_validator(mode="after")
    def redact_unavailable_reference(self) -> TaskAdvancedAutomationPlanRead:
        if self.state in {"not_configured", "restricted"} and self.reference is not None:
            raise ValueError("未配置或受限 AutomationPlan 不得暴露引用。")
        if self.state in {"complete", "missing"} and self.reference is None:
            raise ValueError("可见或缺失 AutomationPlan 必须保留稳定引用。")
        return self


class TaskAdvancedProgramRunRead(TaskAdvancedDetailContractModel):
    run_id: str
    program_run_status: ProgramRunStatus
    runner: TaskAdvancedRunnerRead
    domain_run_ref: str | None
    automation_plan: TaskAdvancedAutomationPlanRead
    queue: TaskAdvancedQueueRead
    attempts: tuple[TaskAdvancedAttemptRead, ...]
    configuration_hash: str
    environment_hash: str
    fingerprint: str
    idempotency_namespace: str
    idempotency_key: str
    correlation_id: str
    retry_of_run_id: str | None
    checkpoint: TaskAdvancedCheckpointRead | None
    input_snapshot_count: int
    required_artifact_kinds: tuple[str, ...]
    lock_version: int
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def keep_attempts_stable(self) -> TaskAdvancedProgramRunRead:
        if tuple(item.number for item in self.attempts) != tuple(
            range(1, len(self.attempts) + 1)
        ):
            raise ValueError("高级详情 attempt 必须按 number 连续升序排列。")
        return self


class TaskAdvancedDetailRead(TaskAdvancedDetailContractModel):
    task_id: str
    task_status: TaskStatus
    program_runs: tuple[TaskAdvancedProgramRunRead, ...]
    generated_from_updated_at: datetime

    @model_validator(mode="after")
    def keep_runs_stable(self) -> TaskAdvancedDetailRead:
        expected = sorted(
            self.program_runs,
            key=lambda item: (-item.updated_at.timestamp(), item.run_id),
        )
        if list(self.program_runs) != expected:
            raise ValueError("高级 ProgramRun 必须按更新时间倒序、run_id 正序排列。")
        return self


__all__ = (
    "TaskAdvancedAttemptFailureRead",
    "TaskAdvancedAttemptRead",
    "TaskAdvancedAutomationPlanRead",
    "TaskAdvancedCheckpointRead",
    "TaskAdvancedDetailPathParams",
    "TaskAdvancedDetailRead",
    "TaskAdvancedProgramRunRead",
    "TaskAdvancedQueueRead",
    "TaskAdvancedRunnerRead",
)
